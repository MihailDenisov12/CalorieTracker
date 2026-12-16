"""Графический интерфейс разделов «Энергетический баланс» и «Анализ прогресса»."""

from contextlib import closing
from datetime import date, timedelta
import math

from PySide6.QtCore import QDate, Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDateEdit,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from analytics.charts import CalorieChartWidget, WeightChartWidget
from analytics.energy import (
    get_daily_energy_balance,
    get_period_energy_stats,
    update_calorie_target,
)
from analytics.weight import (
    DuplicateWeightRecordError,
    WeightRecord,
    add_weight_record,
    delete_weight_record,
    get_weight_progress,
    update_target_weight,
    update_weight_record,
)
from common.context import AppContext
from common.pages import BasePage
from database.connection import get_connection

SECONDARY_BUTTON_STYLE = """
QPushButton {
    background-color: white;
    color: #387565;
    border: 1px solid #DCE2E7;
    border-radius: 6px;
    padding: 6px 14px;
    font-weight: 600;
}
QPushButton:hover {
    background-color: #F1F5F4;
    border-color: #387565;
}
QPushButton:pressed {
    background-color: #DDECE6;
}
QPushButton:disabled {
    background-color: #F8FAFC;
    color: #94A3B8;
    border-color: #E2E8F0;
}
"""

ACTION_LINK_STYLE = """
QPushButton {
    background-color: transparent;
    color: #387565;
    border: none;
    padding: 2px 6px;
    font-weight: 600;
}
QPushButton:hover {
    color: #183B36;
    text-decoration: underline;
}
"""

DANGER_LINK_STYLE = """
QPushButton {
    background-color: transparent;
    color: #B91C1C;
    border: none;
    padding: 2px 6px;
    font-weight: 600;
}
QPushButton:hover {
    color: #7F1D1D;
    text-decoration: underline;
}
"""

MUTED_LABEL_STYLE = "color: #64748B; font-size: 13px;"
SECTION_TITLE_STYLE = "font-size: 18px; font-weight: bold; color: #1E293B;"
METRIC_TITLE_STYLE = "color: #64748B; font-size: 13px;"
METRIC_VALUE_STYLE = "font-size: 24px; font-weight: bold; color: #1E293B;"
METRIC_HINT_STYLE = "color: #64748B; font-size: 12px;"


def _to_qdate(value: date) -> QDate:
    """Преобразует datetime.date в QDate."""

    return QDate(value.year, value.month, value.day)


def _qdate_to_iso(value: QDate) -> str:
    """Преобразует QDate в строку ГГГГ-ММ-ДД."""

    return date(value.year(), value.month(), value.day()).isoformat()


def _format_display_date(iso_date: str) -> str:
    """Преобразует дату ГГГГ-ММ-ДД в формат ДД.ММ.ГГГГ."""

    return date.fromisoformat(iso_date).strftime("%d.%m.%Y")


def _format_int_with_spaces(value: int) -> str:
    """Форматирует целое число с пробелом в качестве разделителя разрядов."""

    return f"{abs(value):,}".replace(",", " ")


def _format_calories(value: float | None, signed: bool = False) -> str:
    """Форматирует калорийность для отображения в интерфейсе."""

    if value is None:
        return "Нет данных"

    rounded = round(value)
    digits = _format_int_with_spaces(rounded)
    if rounded < 0:
        return f"−{digits} ккал"
    if signed and rounded > 0:
        return f"+{digits} ккал"
    return f"{digits} ккал"


def _format_weight(value: float | None, signed: bool = False) -> str:
    """Форматирует массу тела в килограммах с десятичной запятой."""

    if value is None:
        return "Нет данных"

    rounded = round(value, 1)
    if abs(rounded) < 0.05:
        rounded = 0.0

    formatted = f"{abs(rounded):.1f}".replace(".", ",")
    if rounded < 0:
        return f"−{formatted} кг"
    if signed and rounded > 0:
        return f"+{formatted} кг"
    return f"{formatted} кг"


def _parse_positive_float(raw_text: str, field_name: str) -> float:
    """Парсит положительное число из текстового поля (поддерживает запятую)."""

    cleaned = raw_text.strip().replace(",", ".")
    if not cleaned:
        raise ValueError(f"Укажите поле «{field_name}»")

    try:
        value = float(cleaned)
    except ValueError as error:
        raise ValueError(f"Поле «{field_name}» должно содержать число") from error

    if not math.isfinite(value) or value <= 0:
        raise ValueError(f"Поле «{field_name}» должно быть больше нуля")

    return value


CALENDAR_STYLE = """
QCalendarWidget QWidget {
    background-color: white;
    color: #1E293B;
}
QCalendarWidget QWidget#qt_calendar_navigationbar {
    background-color: #E8EEEB;
}
QCalendarWidget QToolButton {
    background-color: transparent;
    color: #1E293B;
    font-weight: 600;
    padding: 4px 8px;
    border-radius: 4px;
}
QCalendarWidget QToolButton:hover {
    background-color: #DDECE6;
}
QCalendarWidget QMenu {
    background-color: white;
    color: #1E293B;
    border: 1px solid #DCE2E7;
}
QCalendarWidget QSpinBox {
    background-color: white;
    color: #1E293B;
    border: 1px solid #DCE2E7;
    border-radius: 4px;
    padding: 2px 4px;
}
QCalendarWidget QAbstractItemView:enabled {
    background-color: white;
    color: #1E293B;
    selection-background-color: #387565;
    selection-color: white;
}
QCalendarWidget QAbstractItemView:disabled {
    color: #CBD5E1;
}
"""


def _create_date_edit(initial_date: date) -> QDateEdit:
    """Создаёт поле выбора даты с календарём и ограничением до сегодня."""

    edit = QDateEdit()
    edit.setCalendarPopup(True)
    edit.setDisplayFormat("dd.MM.yyyy")
    edit.setMinimumWidth(140)
    edit.setMaximumDate(_to_qdate(date.today()))
    edit.setDate(_to_qdate(initial_date))
    edit.calendarWidget().setStyleSheet(CALENDAR_STYLE)
    return edit


class _MetricCard(QFrame):
    """Информационная карточка с заголовком, крупным значением и подписью."""

    def __init__(self, title: str, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("card")
        self.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Fixed,
        )
        self.setMinimumHeight(104)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 14, 16, 14)
        layout.setSpacing(4)

        self.title_label = QLabel(title)
        self.title_label.setStyleSheet(METRIC_TITLE_STYLE)

        self.value_label = QLabel("Нет данных")
        self.value_label.setStyleSheet(METRIC_VALUE_STYLE)

        self.hint_label = QLabel("")
        self.hint_label.setStyleSheet(METRIC_HINT_STYLE)
        self.hint_label.setVisible(False)

        layout.addWidget(self.title_label)
        layout.addWidget(self.value_label)
        layout.addWidget(self.hint_label)
        layout.addStretch()

    def set_metric(self, value_text: str, hint_text: str = "") -> None:
        """Обновляет значение и необязательную поясняющую подпись."""

        self.value_label.setText(value_text)
        self.hint_label.setText(hint_text)
        self.hint_label.setVisible(bool(hint_text))


class _CalorieTargetDialog(QDialog):
    """Диалог установки суточной цели калорийности питания."""

    def __init__(
        self,
        current_target: float | None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Цель питания")
        self.setModal(True)
        self.setMinimumWidth(360)
        self.target_value: float | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        title = QLabel("Изменить суточную цель питания")
        title.setStyleSheet(SECTION_TITLE_STYLE)

        note = QLabel(
            "Новая цель начнёт действовать с сегодняшней даты "
            "и не изменит показатели за прошлые дни."
        )
        note.setWordWrap(True)
        note.setStyleSheet(MUTED_LABEL_STYLE)

        field_label = QLabel("Целевая калорийность, ккал")
        self.target_input = QLineEdit()
        self.target_input.setPlaceholderText("Например: 2200")
        if current_target is not None:
            self.target_input.setText(str(round(current_target)))

        buttons_row = QHBoxLayout()
        buttons_row.setSpacing(10)

        self.cancel_button = QPushButton("Отмена")
        self.cancel_button.setStyleSheet(SECONDARY_BUTTON_STYLE)
        self.cancel_button.clicked.connect(self.reject)

        self.save_button = QPushButton("Сохранить")
        self.save_button.clicked.connect(self._on_save)

        buttons_row.addWidget(self.cancel_button)
        buttons_row.addStretch()
        buttons_row.addWidget(self.save_button)

        layout.addWidget(title)
        layout.addWidget(note)
        layout.addWidget(field_label)
        layout.addWidget(self.target_input)
        layout.addLayout(buttons_row)

    def _on_save(self) -> None:
        try:
            self.target_value = _parse_positive_float(
                self.target_input.text(),
                "Целевая калорийность",
            )
        except ValueError as error:
            QMessageBox.warning(self, "Некорректные данные", str(error))
            return

        self.accept()


class _TargetWeightDialog(QDialog):
    """Диалог установки или сброса целевой массы тела."""

    def __init__(
        self,
        current_target: float | None,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Целевая масса тела")
        self.setModal(True)
        self.setMinimumWidth(360)
        self.target_weight: float | None = current_target

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        title = QLabel("Целевая масса тела")
        title.setStyleSheet(SECTION_TITLE_STYLE)

        note = QLabel(
            "Укажите целевую массу в килограммах. "
            "Оставьте поле пустым, чтобы убрать цель."
        )
        note.setWordWrap(True)
        note.setStyleSheet(MUTED_LABEL_STYLE)

        field_label = QLabel("Целевая масса, кг")
        self.weight_input = QLineEdit()
        self.weight_input.setPlaceholderText("Например: 80,0")
        if current_target is not None:
            self.weight_input.setText(f"{current_target:.1f}".replace(".", ","))

        buttons_row = QHBoxLayout()
        buttons_row.setSpacing(10)

        self.cancel_button = QPushButton("Отмена")
        self.cancel_button.setStyleSheet(SECONDARY_BUTTON_STYLE)
        self.cancel_button.clicked.connect(self.reject)

        self.save_button = QPushButton("Сохранить")
        self.save_button.clicked.connect(self._on_save)

        buttons_row.addWidget(self.cancel_button)
        buttons_row.addStretch()
        buttons_row.addWidget(self.save_button)

        layout.addWidget(title)
        layout.addWidget(note)
        layout.addWidget(field_label)
        layout.addWidget(self.weight_input)
        layout.addLayout(buttons_row)

    def _on_save(self) -> None:
        raw_text = self.weight_input.text().strip()
        if not raw_text:
            self.target_weight = None
            self.accept()
            return

        try:
            self.target_weight = _parse_positive_float(
                raw_text,
                "Целевая масса",
            )
        except ValueError as error:
            QMessageBox.warning(self, "Некорректные данные", str(error))
            return

        self.accept()


class _WeightRecordDialog(QDialog):
    """Диалог редактирования существующей записи взвешивания."""

    def __init__(
        self,
        record: WeightRecord,
        parent: QWidget | None = None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Редактирование взвешивания")
        self.setModal(True)
        self.setMinimumWidth(360)
        self.selected_date: str = record.record_date
        self.weight_value: float = record.weight_kg

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(12)

        title = QLabel("Изменить результат взвешивания")
        title.setStyleSheet(SECTION_TITLE_STYLE)

        date_label = QLabel("Дата взвешивания")
        self.date_edit = _create_date_edit(
            date.fromisoformat(record.record_date)
        )

        weight_label = QLabel("Масса тела, кг")
        self.weight_input = QLineEdit(
            f"{record.weight_kg:.1f}".replace(".", ",")
        )
        self.weight_input.setPlaceholderText("Введите массу")

        buttons_row = QHBoxLayout()
        buttons_row.setSpacing(10)

        self.cancel_button = QPushButton("Отмена")
        self.cancel_button.setStyleSheet(SECONDARY_BUTTON_STYLE)
        self.cancel_button.clicked.connect(self.reject)

        self.save_button = QPushButton("Сохранить")
        self.save_button.clicked.connect(self._on_save)

        buttons_row.addWidget(self.cancel_button)
        buttons_row.addStretch()
        buttons_row.addWidget(self.save_button)

        layout.addWidget(title)
        layout.addWidget(date_label)
        layout.addWidget(self.date_edit)
        layout.addWidget(weight_label)
        layout.addWidget(self.weight_input)
        layout.addLayout(buttons_row)

    def _on_save(self) -> None:
        try:
            self.weight_value = _parse_positive_float(
                self.weight_input.text(),
                "Масса тела",
            )
        except ValueError as error:
            QMessageBox.warning(self, "Некорректные данные", str(error))
            return

        self.selected_date = _qdate_to_iso(self.date_edit.date())
        self.accept()


class EnergyBalancePage(BasePage):
    """Страница «Энергетический баланс» (суточные показатели и статистика)."""

    def __init__(self, context: AppContext):
        super().__init__(context)
        self._current_target: float | None = None

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)

        scroll_area = QScrollArea()
        scroll_area.setObjectName("analyticsScroll")
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setStyleSheet(
            "QScrollArea#analyticsScroll {"
            " background-color: #F5F6F8; border: none; }"
        )

        content = QWidget()
        content.setObjectName("analyticsScrollContent")
        content.setStyleSheet(
            "QWidget#analyticsScrollContent { background-color: #F5F6F8; }"
        )
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(18)

        # Верхняя строка: заголовок и переключатель даты.
        header_row = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)

        heading = QLabel("Энергетический баланс")
        heading.setObjectName("pageTitle")
        subtitle = QLabel("Суточные показатели и статистика за период")
        subtitle.setStyleSheet(MUTED_LABEL_STYLE)

        title_box.addWidget(heading)
        title_box.addWidget(subtitle)
        header_row.addLayout(title_box)
        header_row.addStretch()

        date_controls = QHBoxLayout()
        date_controls.setSpacing(6)

        self.prev_date_button = QPushButton("‹")
        self.prev_date_button.setFixedWidth(36)
        self.prev_date_button.setStyleSheet(SECONDARY_BUTTON_STYLE)
        self.prev_date_button.clicked.connect(self._go_previous_day)

        self.date_edit = _create_date_edit(date.today())
        self.date_edit.dateChanged.connect(self._on_selected_date_changed)

        self.next_date_button = QPushButton("›")
        self.next_date_button.setFixedWidth(36)
        self.next_date_button.setStyleSheet(SECONDARY_BUTTON_STYLE)
        self.next_date_button.clicked.connect(self._go_next_day)

        date_controls.addWidget(self.prev_date_button)
        date_controls.addWidget(self.date_edit)
        date_controls.addWidget(self.next_date_button)
        header_row.addLayout(date_controls)
        layout.addLayout(header_row)

        # Четыре карточки суточных показателей + кнопка изменения цели под второй.
        cards_grid = QGridLayout()
        cards_grid.setHorizontalSpacing(14)
        cards_grid.setVerticalSpacing(8)

        self.tdee_card = _MetricCard("Расчётный расход")
        self.target_card = _MetricCard("Цель питания")
        self.consumed_card = _MetricCard("Потреблено")
        self.balance_card = _MetricCard("Оценочный баланс")

        self.change_target_button = QPushButton("Изменить цель")
        self.change_target_button.setStyleSheet(SECONDARY_BUTTON_STYLE)
        self.change_target_button.clicked.connect(self._open_target_dialog)

        cards_grid.addWidget(self.tdee_card, 0, 0)
        cards_grid.addWidget(self.target_card, 0, 1)
        cards_grid.addWidget(self.consumed_card, 0, 2)
        cards_grid.addWidget(self.balance_card, 0, 3)
        cards_grid.addWidget(self.change_target_button, 1, 1)

        for col in range(4):
            cards_grid.setColumnStretch(col, 1)
        layout.addLayout(cards_grid)

        # Карточка статистики за выбранный период.
        stats_card = QFrame()
        stats_card.setObjectName("card")
        stats_layout = QVBoxLayout(stats_card)
        stats_layout.setContentsMargins(18, 16, 18, 16)
        stats_layout.setSpacing(12)

        stats_header = QHBoxLayout()
        stats_title = QLabel("Статистика питания")
        stats_title.setStyleSheet(SECTION_TITLE_STYLE)
        stats_header.addWidget(stats_title)
        stats_header.addStretch()

        today = date.today()
        self.period_start_edit = _create_date_edit(today - timedelta(days=6))
        self.period_end_edit = _create_date_edit(today)
        self.period_start_edit.dateChanged.connect(self._on_period_changed)
        self.period_end_edit.dateChanged.connect(self._on_period_changed)

        period_box = QHBoxLayout()
        period_box.setSpacing(6)
        period_label = QLabel("Период:")
        period_label.setStyleSheet(MUTED_LABEL_STYLE)
        dash_label = QLabel("—")
        dash_label.setStyleSheet(MUTED_LABEL_STYLE)

        period_box.addWidget(period_label)
        period_box.addWidget(self.period_start_edit)
        period_box.addWidget(dash_label)
        period_box.addWidget(self.period_end_edit)
        stats_header.addLayout(period_box)
        stats_layout.addLayout(stats_header)

        summary_row = QHBoxLayout()
        self.avg_calories_label = QLabel("Среднее потребление: Нет данных")
        self.avg_calories_label.setStyleSheet(
            "font-size: 15px; font-weight: bold; color: #1E293B;"
        )
        self.total_balance_label = QLabel("Баланс за период: Нет данных")
        self.total_balance_label.setStyleSheet(
            "font-size: 15px; font-weight: bold; color: #1E293B;"
        )
        self.total_balance_label.setAlignment(Qt.AlignmentFlag.AlignRight)

        summary_row.addWidget(self.avg_calories_label)
        summary_row.addStretch()
        summary_row.addWidget(self.total_balance_label)
        stats_layout.addLayout(summary_row)

        chart_caption = QLabel("Потребление по дням, ккал")
        chart_caption.setStyleSheet(MUTED_LABEL_STYLE)
        stats_layout.addWidget(chart_caption)

        self.calorie_chart = CalorieChartWidget(min_height=270)
        stats_layout.addWidget(self.calorie_chart)

        layout.addWidget(stats_card)
        layout.addStretch()

        scroll_area.setWidget(content)
        outer_layout.addWidget(scroll_area)

        self.refresh()

    def _sync_date_limits(self) -> None:
        """Обновляет верхнюю границу дат и доступность кнопки «завтра»."""

        today_qdate = _to_qdate(date.today())
        self.date_edit.setMaximumDate(today_qdate)
        self.period_start_edit.setMaximumDate(today_qdate)
        self.period_end_edit.setMaximumDate(today_qdate)
        self.next_date_button.setEnabled(self.date_edit.date() < today_qdate)

    def _go_previous_day(self) -> None:
        self.date_edit.setDate(self.date_edit.date().addDays(-1))

    def _go_next_day(self) -> None:
        next_day = self.date_edit.date().addDays(1)
        if next_day <= _to_qdate(date.today()):
            self.date_edit.setDate(next_day)

    def _on_selected_date_changed(self) -> None:
        self._sync_date_limits()
        self.refresh()

    def _on_period_changed(self) -> None:
        # Не допускаем, чтобы начало периода оказалось позже конца.
        if self.period_start_edit.date() > self.period_end_edit.date():
            sender = self.sender()
            if sender is self.period_start_edit:
                self.period_end_edit.blockSignals(True)
                self.period_end_edit.setDate(self.period_start_edit.date())
                self.period_end_edit.blockSignals(False)
            else:
                self.period_start_edit.blockSignals(True)
                self.period_start_edit.setDate(self.period_end_edit.date())
                self.period_start_edit.blockSignals(False)
        self.refresh()

    def _open_target_dialog(self) -> None:
        dialog = _CalorieTargetDialog(self._current_target, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return
        if dialog.target_value is None:
            return

        try:
            with closing(get_connection(self.context.db_path)) as connection:
                update_calorie_target(
                    connection,
                    self.context.user_id,
                    dialog.target_value,
                )
        except ValueError as error:
            QMessageBox.warning(self, "Ошибка сохранения", str(error))
            return

        self.refresh()

    def refresh(self) -> None:
        """Перечитывает суточные показатели и статистику периода из БД."""

        self._sync_date_limits()
        selected_date = _qdate_to_iso(self.date_edit.date())
        start_date = _qdate_to_iso(self.period_start_edit.date())
        end_date = _qdate_to_iso(self.period_end_edit.date())

        with closing(get_connection(self.context.db_path)) as connection:
            daily = get_daily_energy_balance(
                connection,
                self.context.user_id,
                selected_date,
            )
            stats = get_period_energy_stats(
                connection,
                self.context.user_id,
                start_date,
                end_date,
            )

        self._current_target = daily.calorie_target

        self.tdee_card.set_metric(
            _format_calories(daily.tdee),
            "" if daily.tdee is not None else "Заполните профиль и вес",
        )
        self.target_card.set_metric(
            _format_calories(daily.calorie_target)
            if daily.calorie_target is not None
            else "Не установлена",
        )
        self.consumed_card.set_metric(
            _format_calories(daily.consumed_calories),
            "" if daily.has_records else "Нет записей за день",
        )

        if daily.balance is None:
            balance_hint = ""
            if not daily.has_records:
                balance_hint = "Нет записей о питании"
            elif daily.tdee is None:
                balance_hint = "Нет расчётного расхода"
            self.balance_card.set_metric("Нет данных", balance_hint)
        else:
            status_hint = (
                "Предварительно" if daily.is_preliminary else "Учёт завершён"
            )
            self.balance_card.set_metric(
                _format_calories(daily.balance, signed=True),
                status_hint,
            )

        if stats.average_calories is None:
            self.avg_calories_label.setText("Среднее потребление: Нет данных")
        else:
            self.avg_calories_label.setText(
                f"Среднее потребление: "
                f"{_format_calories(stats.average_calories)}/сутки"
            )

        if stats.total_balance is None:
            self.total_balance_label.setText("Баланс за период: Нет данных")
        else:
            self.total_balance_label.setText(
                f"Баланс за период: "
                f"{_format_calories(stats.total_balance, signed=True)}"
            )

        self.calorie_chart.update_chart(
            stats.days,
            start_date=start_date,
            end_date=end_date,
            show_preliminary_note=True,
        )


class ProgressAnalysisPage(BasePage):
    """Страница «Анализ прогресса» (взвешивания, цель и два графика)."""

    def __init__(self, context: AppContext):
        super().__init__(context)
        self._current_target_weight: float | None = None

        outer_layout = QVBoxLayout(self)
        outer_layout.setContentsMargins(0, 0, 0, 0)

        scroll_area = QScrollArea()
        scroll_area.setObjectName("analyticsScroll")
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setStyleSheet(
            "QScrollArea#analyticsScroll {"
            " background-color: #F5F6F8; border: none; }"
        )

        content = QWidget()
        content.setObjectName("analyticsScrollContent")
        content.setStyleSheet(
            "QWidget#analyticsScrollContent { background-color: #F5F6F8; }"
        )
        layout = QVBoxLayout(content)
        layout.setContentsMargins(24, 20, 24, 24)
        layout.setSpacing(18)

        # Заголовок и выбор периода.
        header_row = QHBoxLayout()
        title_box = QVBoxLayout()
        title_box.setSpacing(2)

        heading = QLabel("Анализ прогресса")
        heading.setObjectName("pageTitle")
        subtitle = QLabel("История взвешиваний и сопоставление с питанием")
        subtitle.setStyleSheet(MUTED_LABEL_STYLE)

        title_box.addWidget(heading)
        title_box.addWidget(subtitle)
        header_row.addLayout(title_box)
        header_row.addStretch()

        today = date.today()
        self.period_start_edit = _create_date_edit(today - timedelta(days=6))
        self.period_end_edit = _create_date_edit(today)
        self.period_start_edit.dateChanged.connect(self._on_period_changed)
        self.period_end_edit.dateChanged.connect(self._on_period_changed)

        period_box = QHBoxLayout()
        period_box.setSpacing(6)
        period_label = QLabel("Период:")
        period_label.setStyleSheet(MUTED_LABEL_STYLE)
        dash_label = QLabel("—")
        dash_label.setStyleSheet(MUTED_LABEL_STYLE)

        period_box.addWidget(period_label)
        period_box.addWidget(self.period_start_edit)
        period_box.addWidget(dash_label)
        period_box.addWidget(self.period_end_edit)
        header_row.addLayout(period_box)
        layout.addLayout(header_row)

        # Четыре верхние карточки показателей.
        cards_grid = QGridLayout()
        cards_grid.setHorizontalSpacing(14)
        cards_grid.setVerticalSpacing(8)

        self.current_weight_card = _MetricCard("Текущая масса")
        self.target_weight_card = _MetricCard("Целевая масса")
        self.period_change_card = _MetricCard("Изменение за период")
        self.to_target_card = _MetricCard("До цели")

        self.change_target_button = QPushButton("Изменить цель")
        self.change_target_button.setStyleSheet(SECONDARY_BUTTON_STYLE)
        self.change_target_button.clicked.connect(
            self._open_target_weight_dialog
        )

        cards_grid.addWidget(self.current_weight_card, 0, 0)
        cards_grid.addWidget(self.target_weight_card, 0, 1)
        cards_grid.addWidget(self.period_change_card, 0, 2)
        cards_grid.addWidget(self.to_target_card, 0, 3)
        cards_grid.addWidget(self.change_target_button, 1, 1)

        for col in range(4):
            cards_grid.setColumnStretch(col, 1)
        layout.addLayout(cards_grid)

        # Два графика рядом: динамика массы тела и потребление калорий.
        charts_row = QHBoxLayout()
        charts_row.setSpacing(14)

        weight_chart_card = QFrame()
        weight_chart_card.setObjectName("card")
        weight_chart_layout = QVBoxLayout(weight_chart_card)
        weight_chart_layout.setContentsMargins(16, 14, 16, 14)
        weight_chart_layout.setSpacing(8)

        weight_chart_title = QLabel("Динамика массы тела, кг")
        weight_chart_title.setStyleSheet(SECTION_TITLE_STYLE)
        self.weight_chart = WeightChartWidget(min_height=225)
        weight_chart_layout.addWidget(weight_chart_title)
        weight_chart_layout.addWidget(self.weight_chart)

        calorie_chart_card = QFrame()
        calorie_chart_card.setObjectName("card")
        calorie_chart_layout = QVBoxLayout(calorie_chart_card)
        calorie_chart_layout.setContentsMargins(16, 14, 16, 14)
        calorie_chart_layout.setSpacing(8)

        calorie_chart_title = QLabel("Потребление калорий")
        calorie_chart_title.setStyleSheet(SECTION_TITLE_STYLE)
        self.calorie_chart = CalorieChartWidget(min_height=225)
        calorie_chart_layout.addWidget(calorie_chart_title)
        calorie_chart_layout.addWidget(self.calorie_chart)

        charts_row.addWidget(weight_chart_card, 1)
        charts_row.addWidget(calorie_chart_card, 1)
        layout.addLayout(charts_row)

        # Нижний ряд: история взвешиваний и форма добавления нового измерения.
        bottom_row = QHBoxLayout()
        bottom_row.setSpacing(14)

        history_card = QFrame()
        history_card.setObjectName("card")
        history_layout = QVBoxLayout(history_card)
        history_layout.setContentsMargins(16, 14, 16, 14)
        history_layout.setSpacing(10)

        history_title = QLabel("История взвешиваний")
        history_title.setStyleSheet(SECTION_TITLE_STYLE)
        history_layout.addWidget(history_title)

        self.empty_history_label = QLabel(
            "За выбранный период взвешиваний нет"
        )
        self.empty_history_label.setStyleSheet(MUTED_LABEL_STYLE)
        self.empty_history_label.setVisible(False)
        history_layout.addWidget(self.empty_history_label)

        self.weight_table = QTableWidget(0, 3)
        self.weight_table.setHorizontalHeaderLabels(
            ["Дата", "Масса тела", "Действия"]
        )
        self.weight_table.verticalHeader().setVisible(False)
        self.weight_table.setEditTriggers(
            QAbstractItemView.EditTrigger.NoEditTriggers
        )
        self.weight_table.setSelectionMode(
            QAbstractItemView.SelectionMode.NoSelection
        )
        self.weight_table.setMinimumHeight(180)
        header = self.weight_table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Fixed)
        self.weight_table.setColumnWidth(2, 155)
        history_layout.addWidget(self.weight_table)

        add_card = QFrame()
        add_card.setObjectName("card")
        add_layout = QVBoxLayout(add_card)
        add_layout.setContentsMargins(16, 14, 16, 14)
        add_layout.setSpacing(12)

        add_title = QLabel("Добавить взвешивание")
        add_title.setStyleSheet(SECTION_TITLE_STYLE)
        add_layout.addWidget(add_title)

        fields_row = QHBoxLayout()
        fields_row.setSpacing(12)

        date_col = QVBoxLayout()
        date_col.setSpacing(4)
        date_col_label = QLabel("Дата")
        date_col_label.setStyleSheet(MUTED_LABEL_STYLE)
        self.add_date_edit = _create_date_edit(today)
        date_col.addWidget(date_col_label)
        date_col.addWidget(self.add_date_edit)

        weight_col = QVBoxLayout()
        weight_col.setSpacing(4)
        weight_col_label = QLabel("Масса тела, кг")
        weight_col_label.setStyleSheet(MUTED_LABEL_STYLE)
        self.add_weight_input = QLineEdit()
        self.add_weight_input.setPlaceholderText("Введите массу")
        self.add_weight_input.returnPressed.connect(self._on_add_weight)
        weight_col.addWidget(weight_col_label)
        weight_col.addWidget(self.add_weight_input)

        fields_row.addLayout(date_col, 1)
        fields_row.addLayout(weight_col, 1)
        add_layout.addLayout(fields_row)

        add_button_row = QHBoxLayout()
        add_button_row.addStretch()
        self.add_weight_button = QPushButton("Сохранить")
        self.add_weight_button.setMinimumWidth(140)
        self.add_weight_button.clicked.connect(self._on_add_weight)
        add_button_row.addWidget(self.add_weight_button)
        add_layout.addLayout(add_button_row)
        add_layout.addStretch()

        bottom_row.addWidget(history_card, 1)
        bottom_row.addWidget(add_card, 1)
        layout.addLayout(bottom_row)
        layout.addStretch()

        scroll_area.setWidget(content)
        outer_layout.addWidget(scroll_area)

        self.refresh()

    def _sync_date_limits(self) -> None:
        today_qdate = _to_qdate(date.today())
        self.period_start_edit.setMaximumDate(today_qdate)
        self.period_end_edit.setMaximumDate(today_qdate)
        self.add_date_edit.setMaximumDate(today_qdate)

    def _on_period_changed(self) -> None:
        if self.period_start_edit.date() > self.period_end_edit.date():
            sender = self.sender()
            if sender is self.period_start_edit:
                self.period_end_edit.blockSignals(True)
                self.period_end_edit.setDate(self.period_start_edit.date())
                self.period_end_edit.blockSignals(False)
            else:
                self.period_start_edit.blockSignals(True)
                self.period_start_edit.setDate(self.period_end_edit.date())
                self.period_start_edit.blockSignals(False)
        self.refresh()

    def _open_target_weight_dialog(self) -> None:
        dialog = _TargetWeightDialog(self._current_target_weight, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        try:
            with closing(get_connection(self.context.db_path)) as connection:
                update_target_weight(
                    connection,
                    self.context.user_id,
                    dialog.target_weight,
                )
        except ValueError as error:
            QMessageBox.warning(self, "Ошибка сохранения", str(error))
            return

        self.refresh()

    def _ask_yes_no(self, title: str, text: str) -> bool:
        message = QMessageBox(self)
        message.setWindowTitle(title)
        message.setText(text)
        message.setIcon(QMessageBox.Icon.Question)
        message.setStandardButtons(
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        message.button(QMessageBox.StandardButton.Yes).setText("Да")
        message.button(QMessageBox.StandardButton.No).setText("Нет")
        message.setDefaultButton(QMessageBox.StandardButton.No)
        return message.exec() == QMessageBox.StandardButton.Yes.value

    def _confirm_replace(
            self,
            record_date: str,
            existing_weight: float,
    ) -> bool:
        """Запрашивает подтверждение замены существующей записи за дату."""

        return self._ask_yes_no(
            "Запись уже существует",
            (
                f"За {_format_display_date(record_date)} уже сохранено "
                f"взвешивание ({_format_weight(existing_weight)}).\n"
                "Заменить существующую запись?"
            ),
        )

    def _on_add_weight(self) -> None:
        try:
            weight_kg = _parse_positive_float(
                self.add_weight_input.text(),
                "Масса тела",
            )
        except ValueError as error:
            QMessageBox.warning(self, "Некорректные данные", str(error))
            return

        record_date = _qdate_to_iso(self.add_date_edit.date())

        try:
            with closing(get_connection(self.context.db_path)) as connection:
                try:
                    add_weight_record(
                        connection,
                        self.context.user_id,
                        record_date,
                        weight_kg,
                    )
                except DuplicateWeightRecordError as duplicate:
                    if not self._confirm_replace(
                        duplicate.record_date,
                        duplicate.existing_weight_kg,
                    ):
                        return
                    add_weight_record(
                        connection,
                        self.context.user_id,
                        record_date,
                        weight_kg,
                        replace_existing=True,
                    )
        except ValueError as error:
            QMessageBox.warning(self, "Ошибка сохранения", str(error))
            return

        self.add_weight_input.clear()
        self.refresh()

    def _on_edit_weight(self, record: WeightRecord) -> None:
        dialog = _WeightRecordDialog(record, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        try:
            with closing(get_connection(self.context.db_path)) as connection:
                try:
                    update_weight_record(
                        connection,
                        self.context.user_id,
                        record.id,
                        dialog.selected_date,
                        dialog.weight_value,
                    )
                except DuplicateWeightRecordError as duplicate:
                    if not self._confirm_replace(
                        duplicate.record_date,
                        duplicate.existing_weight_kg,
                    ):
                        return
                    update_weight_record(
                        connection,
                        self.context.user_id,
                        record.id,
                        dialog.selected_date,
                        dialog.weight_value,
                        replace_existing=True,
                    )
        except ValueError as error:
            QMessageBox.warning(self, "Ошибка изменения", str(error))
            return

        self.refresh()

    def _on_delete_weight(self, record: WeightRecord) -> None:
        if not self._ask_yes_no(
                "Удаление взвешивания",
                (
                        f"Удалить взвешивание за "
                        f"{_format_display_date(record.record_date)} "
                        f"({_format_weight(record.weight_kg)})?"
                ),
        ):
            return
        try:
            with closing(get_connection(self.context.db_path)) as connection:
                delete_weight_record(
                    connection,
                    self.context.user_id,
                    record.id,
                )
        except ValueError as error:
            QMessageBox.warning(self, "Ошибка удаления", str(error))
            return

        self.refresh()

    def _populate_weight_table(
        self,
        records: tuple[WeightRecord, ...],
    ) -> None:
        """Заполняет таблицу взвешиваний в обратном хронологическом порядке."""

        ordered = list(reversed(records))
        self.weight_table.setRowCount(len(ordered))
        has_records = bool(ordered)
        self.empty_history_label.setVisible(not has_records)
        self.weight_table.setVisible(has_records)

        for row_index, record in enumerate(ordered):
            date_item = QTableWidgetItem(
                _format_display_date(record.record_date)
            )
            weight_item = QTableWidgetItem(_format_weight(record.weight_kg))

            self.weight_table.setItem(row_index, 0, date_item)
            self.weight_table.setItem(row_index, 1, weight_item)

            actions_widget = QWidget()
            actions_widget.setObjectName("tableActions")
            actions_widget.setStyleSheet(
                "QWidget#tableActions { background-color: transparent; }"
            )
            actions_layout = QHBoxLayout(actions_widget)
            actions_layout.setContentsMargins(6, 2, 6, 2)
            actions_layout.setSpacing(8)
            actions_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

            edit_button = QPushButton("Изм.")
            edit_button.setStyleSheet(ACTION_LINK_STYLE)
            edit_button.setSizePolicy(
                QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed
            )
            edit_button.clicked.connect(
                lambda checked=False, item=record: self._on_edit_weight(item)
            )

            delete_button = QPushButton("Удалить")
            delete_button.setStyleSheet(DANGER_LINK_STYLE)
            delete_button.setSizePolicy(
                QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed
            )
            delete_button.clicked.connect(
                lambda checked=False, item=record: self._on_delete_weight(item)
            )

            actions_layout.addWidget(edit_button)
            actions_layout.addWidget(delete_button)
            self.weight_table.setCellWidget(row_index, 2, actions_widget)
            self.weight_table.setRowHeight(row_index, 38)

    def refresh(self) -> None:
        """Перечитывает взвешивания, цели, графики и таблицу из БД."""

        self._sync_date_limits()
        start_date = _qdate_to_iso(self.period_start_edit.date())
        end_date = _qdate_to_iso(self.period_end_edit.date())

        with closing(get_connection(self.context.db_path)) as connection:
            progress = get_weight_progress(
                connection,
                self.context.user_id,
                start_date,
                end_date,
            )
            energy_stats = get_period_energy_stats(
                connection,
                self.context.user_id,
                start_date,
                end_date,
            )

        self._current_target_weight = progress.target_weight

        current_hint = (
            f"от {_format_display_date(progress.current_weight_date)}"
            if progress.current_weight_date is not None
            else "Нет взвешиваний"
        )
        self.current_weight_card.set_metric(
            _format_weight(progress.current_weight),
            current_hint,
        )

        self.target_weight_card.set_metric(
            _format_weight(progress.target_weight)
            if progress.target_weight is not None
            else "Не установлена",
        )

        if progress.period_change is None:
            change_hint = (
                "Нужно минимум 2 измерения"
                if len(progress.records) == 1
                else ""
            )
            self.period_change_card.set_metric("Нет данных", change_hint)
        else:
            self.period_change_card.set_metric(
                _format_weight(progress.period_change, signed=True),
            )

        if progress.difference_to_target is None:
            self.to_target_card.set_metric("Нет данных")
        else:
            diff = progress.difference_to_target
            if abs(diff) < 0.05:
                diff_hint = "Цель достигнута"
            elif diff > 0:
                diff_hint = "Выше цели"
            else:
                diff_hint = "Ниже цели"
            self.to_target_card.set_metric(
                _format_weight(diff, signed=False),
                diff_hint,
            )

        self.weight_chart.update_chart(progress.records)
        self.calorie_chart.update_chart(
            energy_stats.days,
            start_date=start_date,
            end_date=end_date,
            show_preliminary_note=True,
        )
        self._populate_weight_table(progress.records)


def create_energy_page(context: AppContext):
    """Создаёт страницу «Энергетический баланс»."""

    return EnergyBalancePage(context)


def create_progress_page(context: AppContext):
    """Создаёт страницу «Анализ прогресса»."""

    return ProgressAnalysisPage(context)
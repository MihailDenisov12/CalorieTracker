from contextlib import closing
from math import isfinite
from sqlite3 import Error, Row

from PySide6.QtCore import QDate, QLocale, Qt
from PySide6.QtWidgets import (
    QLabel, QPushButton, QDateEdit, QFrame,
    QTableWidget, QTableWidgetItem, QHeaderView,
    QAbstractItemView, QVBoxLayout, QHBoxLayout, QGridLayout,
    QDialog, QMessageBox, QProgressBar
)

from common.constants import MEAL_TYPES
from common.context import AppContext
from common.energy import get_energy_settings
from common.pages import BasePage
from database.connection import get_connection
from nutrition.calculations import calculate_calories
from nutrition.diary import (
    get_diary_day, get_food_records, get_meal_totals, add_food_record,
    update_food_record, delete_food_record, set_day_completed
)
from nutrition.products import get_products
from nutrition.dialogs import AddFoodDialog, EditFoodDialog


def _format_number(value: float) -> str:
    """Отображает число с точностью до двух знаков без лишних нулей."""
    return f"{value:.2f}".rstrip("0").rstrip(".")


class DiaryPage(BasePage):
    """Страница просмотра дневника питания за выбранную дату."""

    def __init__(self, context: AppContext):
        super().__init__(context)

        self.meal_tables: dict[str, QTableWidget] = {}
        self.meal_total_labels: dict[str, QLabel] = {}
        self.meal_add_buttons: dict[str, QPushButton] = {}
        self.meal_edit_buttons: dict[str, QPushButton] = {}
        self.meal_delete_buttons: dict[str, QPushButton] = {}
        self.meal_records: dict[str, list[Row]] = {
            meal: [] for meal in MEAL_TYPES
        }

        self.day_completed = False

        layout = QVBoxLayout(self)

        heading = QLabel("Дневник питания")
        heading.setObjectName("pageTitle")
        description = QLabel("История питания по датам")

        self.previous_button = QPushButton("<")
        self.next_button = QPushButton(">")

        self.date_edit = QDateEdit(QDate.currentDate())
        self.date_edit.setDisplayFormat("dd.MM.yyyy")
        self.date_edit.setLocale(QLocale(QLocale.Language.Russian))
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setMaximumDate(QDate.currentDate())
        self.date_edit.setMinimumWidth(115)

        date_layout = QHBoxLayout()
        date_layout.addWidget(self.previous_button)
        date_layout.addWidget(self.date_edit)
        date_layout.addWidget(self.next_button)
        date_layout.addStretch()

        summary = QFrame()
        summary.setObjectName("card")
        summary_layout = QVBoxLayout(summary)
        summary_grid = QGridLayout()

        self.total_label = QLabel("0 ккал")
        self.target_label = QLabel("Не задана")
        self.remaining_title = QLabel("Осталось до цели")
        self.remaining_label = QLabel("—")

        for label in (self.total_label, self.target_label, self.remaining_label):
            label.setStyleSheet("font-size: 24px; font-weight: bold;")

        summary_grid.addWidget(QLabel("Потреблено за день"), 0, 0)
        summary_grid.addWidget(QLabel("Суточная цель"), 0, 1)
        summary_grid.addWidget(self.remaining_title, 0, 2)
        summary_grid.addWidget(self.total_label, 1, 0)
        summary_grid.addWidget(self.target_label, 1, 1)
        summary_grid.addWidget(self.remaining_label, 1, 2)

        for column in range(3):
            summary_grid.setColumnStretch(column, 1)

        self.goal_progress = QProgressBar()
        self.goal_progress.setRange(0, 100)
        self.goal_progress.setValue(0)
        self.goal_progress.setFormat("Цель не задана")

        summary_layout.addLayout(summary_grid)
        summary_layout.addWidget(self.goal_progress)

        meals_layout = QGridLayout()

        for index, (meal_type, meal_name) in enumerate(MEAL_TYPES.items()):
            card = self.create_meal_card(meal_type, meal_name)
            meals_layout.addWidget(card, index // 2, index % 2)

        meals_layout.setColumnStretch(0, 1)
        meals_layout.setColumnStretch(1, 1)
        meals_layout.setRowStretch(0, 1)
        meals_layout.setRowStretch(1, 1)

        self.status_label = QLabel("Статус: учёт питания не завершён")
        self.status_label.setTextFormat(Qt.TextFormat.PlainText)
        self.status_label.setWordWrap(True)

        self.complete_button = QPushButton("Завершить день")
        self.complete_button.setEnabled(False)
        self.complete_button.clicked.connect(self.toggle_day_completed)

        status_layout = QHBoxLayout()
        status_layout.addWidget(self.status_label, 1)
        status_layout.addWidget(self.complete_button)

        layout.addWidget(heading)
        layout.addWidget(description)
        layout.addLayout(date_layout)
        layout.addWidget(summary)
        layout.addLayout(meals_layout, 1)
        layout.addLayout(status_layout)

        self.previous_button.clicked.connect(self.previous_day)
        self.next_button.clicked.connect(self.next_day)
        self.date_edit.dateChanged.connect(self.refresh)

        self.update_date_buttons()

    def create_meal_card(self, meal_type: str, meal_name: str) -> QFrame:
        """Создаёт блок приёма пищи и сохраняет ссылки на его виджеты."""
        card = QFrame()
        card.setObjectName("card")
        layout = QVBoxLayout(card)

        heading = QLabel(meal_name)
        heading.setStyleSheet("font-size: 18px; font-weight: bold;")
        total_label = QLabel("0 ккал")

        header_layout = QHBoxLayout()
        header_layout.addWidget(heading)
        header_layout.addStretch()
        header_layout.addWidget(total_label)

        add_button = QPushButton("+ Добавить")
        add_button.clicked.connect(
            lambda checked=False, meal=meal_type: self.add_food(meal)
        )
        self.meal_add_buttons[meal_type] = add_button
        header_layout.addWidget(add_button)

        table = QTableWidget(0, 3)
        table.setHorizontalHeaderLabels(["Продукт", "Масса, г", "ккал"])
        table.verticalHeader().hide()
        table.setAlternatingRowColors(True)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)

        header = table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)

        self.meal_tables[meal_type] = table
        self.meal_total_labels[meal_type] = total_label

        edit_button = QPushButton("Редактировать")
        delete_button = QPushButton("Удалить")
        self.meal_edit_buttons[meal_type] = edit_button
        self.meal_delete_buttons[meal_type] = delete_button

        edit_button.clicked.connect(
            lambda checked=False, meal=meal_type: self.edit_food(meal)
        )
        delete_button.clicked.connect(
            lambda checked=False, meal=meal_type: self.delete_food(meal)
        )
        table.itemSelectionChanged.connect(
            lambda meal=meal_type: self.update_action_buttons(meal)
        )
        self.update_action_buttons(meal_type)

        actions = QHBoxLayout()
        actions.addWidget(edit_button)
        actions.addWidget(delete_button)
        actions.addStretch()

        layout.addLayout(header_layout)
        layout.addWidget(table, 1)
        layout.addLayout(actions)

        return card

    def selected_date(self) -> str:
        """Возвращает выбранную дату в формате, используемом БД."""
        return self.date_edit.date().toString("yyyy-MM-dd")

    def previous_day(self):
        """Переключает календарь на предыдущий день."""
        self.date_edit.setDate(self.date_edit.date().addDays(-1))

    def next_day(self):
        """Переключает календарь на следующий день, если он доступен."""
        next_date = self.date_edit.date().addDays(1)
        if next_date <= self.date_edit.maximumDate():
            self.date_edit.setDate(next_date)

    def update_date_buttons(self):
        """Отключает переход за пределы доступного диапазона дат."""
        current = self.date_edit.date()
        self.previous_button.setEnabled(current > self.date_edit.minimumDate())
        self.next_button.setEnabled(current < self.date_edit.maximumDate())

    def refresh(self):
        """Загружает записи и итоги выбранного дня."""
        self.date_edit.setMaximumDate(QDate.currentDate())
        self.update_date_buttons()
        selected_date = self.selected_date()

        try:
            with closing(get_connection(self.context.db_path)) as connection:
                # Все запросы чтения используют один снимок состояния БД.
                connection.execute("BEGIN")
                day = get_diary_day(connection, self.context.user_id, selected_date)
                records = get_food_records(connection, self.context.user_id, selected_date)
                totals = get_meal_totals(connection, self.context.user_id, selected_date)
                settings = get_energy_settings(connection, self.context.user_id, selected_date)

            target = settings["calorie_target"] if settings is not None else None

            self.fill_tables(records)
            self.show_totals(totals, target)

        except (Error, ValueError) as error:
            self.fill_tables([])
            self.show_totals(None)
            self.update_day_status(None, False)
            self.status_label.setText(f"Ошибка загрузки дневника: {error}")
            return

        self.update_day_status(day, bool(records))

    def fill_tables(self, records: list[Row]):
        """Распределяет записи выбранного дня по четырём таблицам."""
        for meal_type, table in self.meal_tables.items():
            table.clearSelection()
            table.setRowCount(0)
            self.meal_records[meal_type].clear()
            self.update_action_buttons(meal_type)

        for record in records:
            meal_type = record["meal_type"]
            table = self.meal_tables[meal_type]
            self.meal_records[meal_type].append(record)
            row = table.rowCount()
            table.insertRow(row)

            calories = calculate_calories(
                record["calories_per_100g"], record["weight_g"]
            )

            table.setItem(row, 0, QTableWidgetItem(record["product_name"]))
            table.setItem(row, 1, QTableWidgetItem(_format_number(record["weight_g"])))
            table.setItem(row, 2, QTableWidgetItem(_format_number(calories)))

    def show_totals(self, totals: dict[str, float] | None,
                    target: float | None = None):
        """Выводит итоги и обновляет показатели суточной цели."""
        if totals is None:
            for label in self.meal_total_labels.values():
                label.setText("—")
            self.total_label.setText("—")
            self.show_goal(None, None)
            return

        for meal_type, total in totals.items():
            self.meal_total_labels[meal_type].setText(f"{_format_number(total)} ккал")

        daily_total = sum(totals.values())
        self.total_label.setText(f"{_format_number(daily_total)} ккал")
        self.show_goal(daily_total, target)

    def show_goal(self, total: float | None, target: float | None):
        """Отображает цель, остаток и заполнение индикатора."""
        self.remaining_title.setText("Осталось до цели")
        self.remaining_label.setText("—")
        self.goal_progress.setValue(0)

        if total is None:
            self.target_label.setText("—")
            self.goal_progress.setFormat("Нет данных")
            return

        if target is None or not isfinite(target) or target <= 0:
            self.target_label.setText("Не задана")
            self.goal_progress.setFormat("Цель не задана")
            return

        self.target_label.setText(f"{_format_number(target)} ккал")
        remaining = target - total

        if remaining < 0:
            self.remaining_title.setText("Превышение цели")

        self.remaining_label.setText(f"{_format_number(abs(remaining))} ккал")
        percent = int(min(total, target) / target * 100)
        self.goal_progress.setFormat("%p%")
        self.goal_progress.setValue(percent)

    def update_day_status(self, day: Row | None, has_records: bool):
        """Обновляет статус дня и кнопку завершения."""
        self.day_completed = day is not None and bool(day["is_completed"])

        if self.day_completed:
            self.status_label.setText("Статус: учёт питания завершён")
            self.complete_button.setText("Отменить завершение")
        else:
            self.status_label.setText("Статус: учёт питания не завершён")
            self.complete_button.setText("Завершить день")

        self.complete_button.setEnabled(has_records)

    def toggle_day_completed(self):
        """Завершает выбранный день или отменяет его завершение."""
        if not self.complete_button.isEnabled():
            return

        try:
            with closing(get_connection(self.context.db_path)) as connection:
                with connection:
                    set_day_completed(
                        connection, self.context.user_id, self.selected_date(),
                        not self.day_completed
                    )
        except (Error, ValueError) as error:
            QMessageBox.critical(self, "Ошибка изменения статуса дня", str(error))
            self.refresh()
            return

        self.refresh()

    def add_food(self, meal_type: str):
        """Открывает диалог и сохраняет порцию за выбранную дату."""
        selected_date = self.selected_date()

        try:
            with closing(get_connection(self.context.db_path)) as connection:
                products = get_products(connection, self.context.user_id)

        except Error as error:
            QMessageBox.critical(self, "Ошибка загрузки продуктов", str(error))
            return

        dialog = AddFoodDialog(products, selected_date, meal_type, self.context, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        try:
            product_id, weight_g = dialog.values()
            with closing(get_connection(self.context.db_path)) as connection:
                with connection:
                    add_food_record(
                        connection, self.context.user_id, selected_date,
                        product_id, weight_g, meal_type
                    )
        except (Error, ValueError) as error:
            QMessageBox.critical(self, "Ошибка добавления порции", str(error))
            return

        self.refresh()

    def selected_record(self, meal_type: str) -> Row | None:
        """Возвращает выбранную запись указанного приёма пищи."""
        indexes = self.meal_tables[meal_type].selectionModel().selectedRows()
        if not indexes:
            return None
        return self.meal_records[meal_type][indexes[0].row()]

    def update_action_buttons(self, meal_type: str):
        """Разрешает редактирование и удаление только при выборе записи."""
        has_selection = self.selected_record(meal_type) is not None
        self.meal_edit_buttons[meal_type].setEnabled(has_selection)
        self.meal_delete_buttons[meal_type].setEnabled(has_selection)

    def edit_food(self, meal_type: str):
        """Изменяет массу и приём пищи выбранной записи."""
        record = self.selected_record(meal_type)
        if record is None:
            return

        dialog = EditFoodDialog(record, self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        weight_g, new_meal_type = dialog.values()
        try:
            with closing(get_connection(self.context.db_path)) as connection:
                with connection:
                    update_food_record(
                        connection, self.context.user_id, record["id"],
                        weight_g, new_meal_type
                    )
        except (Error, ValueError) as error:
            QMessageBox.critical(self, "Ошибка редактирования порции", str(error))
            return

        self.refresh()

    def delete_food(self, meal_type: str):
        """Удаляет выбранную запись после подтверждения."""
        record = self.selected_record(meal_type)
        if record is None:
            return

        message = QMessageBox(self)
        message.setWindowTitle("Удаление порции")
        message.setTextFormat(Qt.TextFormat.PlainText)
        message.setText(f'Удалить порцию «{record["product_name"]}» из дневника?')
        message.setIcon(QMessageBox.Icon.Question)
        message.setStandardButtons(
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        message.button(QMessageBox.StandardButton.Yes).setText("Да")
        message.button(QMessageBox.StandardButton.No).setText("Нет")
        message.setDefaultButton(QMessageBox.StandardButton.No)

        answer = message.exec()
        if answer != QMessageBox.StandardButton.Yes.value:
            return

        try:
            with closing(get_connection(self.context.db_path)) as connection:
                with connection:
                    delete_food_record(connection, self.context.user_id, record["id"])
        except (Error, ValueError) as error:
            QMessageBox.critical(self, "Ошибка удаления порции", str(error))
            return

        self.refresh()
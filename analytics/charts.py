"""Виджеты графиков потребления калорий и динамики массы тела."""

from collections.abc import Sequence
from datetime import date, timedelta

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from matplotlib.figure import Figure
from PySide6.QtWidgets import QSizePolicy, QVBoxLayout, QWidget

from analytics.energy import DailyEnergyBalance
from analytics.weight import WeightRecord

PRIMARY_COLOR = "#387565"
PRELIMINARY_COLOR = "#B8CDC5"
TEXT_COLOR = "#1E293B"
MUTED_TEXT_COLOR = "#64748B"
GRID_COLOR = "#DCE2E7"
CARD_BG_COLOR = "#FFFFFF"
FONT_FAMILY = ["Segoe UI", "DejaVu Sans"]


def _format_short_date(iso_date: str) -> str:
    """Преобразует дату ГГГГ-ММ-ДД в короткую подпись ДД.ММ."""

    parsed = date.fromisoformat(iso_date)
    return parsed.strftime("%d.%m")


def _format_weight_label(weight_kg: float) -> str:
    """Форматирует массу тела для подписи на графике."""

    return f"{weight_kg:.1f}".replace(".", ",")


def _build_date_sequence(start_iso: str, end_iso: str) -> list[str]:
    """Формирует список всех календарных дат периода включительно."""

    start = date.fromisoformat(start_iso)
    end = date.fromisoformat(end_iso)
    if start > end:
        return []

    total_days = (end - start).days + 1
    return [
        (start + timedelta(days=offset)).isoformat()
        for offset in range(total_days)
    ]


def _select_tick_indices(total_count: int, max_ticks: int = 8) -> list[int]:
    """Выбирает равномерные индексы подписей оси X без наложения."""

    if total_count <= max_ticks:
        return list(range(total_count))

    step = max(1, (total_count - 1) // (max_ticks - 1))
    indices = list(range(0, total_count, step))
    if indices[-1] != total_count - 1:
        indices.append(total_count - 1)
    return indices


class _BaseChartWidget(QWidget):
    """Базовый контейнер для встраивания графика Matplotlib в PySide6."""

    def __init__(self, min_height: int = 230, parent: QWidget | None = None):
        super().__init__(parent)
        self.figure = Figure(
            facecolor=CARD_BG_COLOR,
            layout="constrained",
        )
        self.canvas = FigureCanvasQTAgg(self.figure)
        self.canvas.setSizePolicy(
            QSizePolicy.Policy.Expanding,
            QSizePolicy.Policy.Expanding,
        )
        self.setMinimumHeight(min_height)

        self.has_data = False
        self.empty_message = ""

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.canvas)

    def _prepare_axes(self):
        """Очищает фигуру и создаёт оси с единым стилем приложения."""

        self.figure.clear()
        axes = self.figure.add_subplot(111)
        axes.set_facecolor(CARD_BG_COLOR)
        axes.spines["top"].set_visible(False)
        axes.spines["right"].set_visible(False)
        axes.spines["left"].set_visible(False)
        axes.spines["bottom"].set_color(GRID_COLOR)
        axes.tick_params(
            axis="both",
            colors=MUTED_TEXT_COLOR,
            labelsize=9,
            length=0,
        )
        axes.grid(axis="y", color=GRID_COLOR, linewidth=0.8)
        axes.set_axisbelow(True)
        return axes

    def _draw_empty_state(self, message: str) -> None:
        """Отображает сообщение вместо графика при отсутствии данных."""

        self.has_data = False
        self.empty_message = message

        self.figure.clear()
        axes = self.figure.add_subplot(111)
        axes.set_facecolor(CARD_BG_COLOR)
        axes.axis("off")
        axes.text(
            0.5,
            0.5,
            message,
            ha="center",
            va="center",
            color=MUTED_TEXT_COLOR,
            fontsize=11,
            fontfamily=FONT_FAMILY,
            transform=axes.transAxes,
        )
        self.canvas.draw_idle()


class CalorieChartWidget(_BaseChartWidget):
    """Столбчатая диаграмма суточного потребления калорий за период."""

    def __init__(self, min_height: int = 230, parent: QWidget | None = None):
        super().__init__(min_height=min_height, parent=parent)
        self.update_chart([])

    def update_chart(
        self,
        days: Sequence[DailyEnergyBalance],
        start_date: str | None = None,
        end_date: str | None = None,
        show_preliminary_note: bool = True,
    ) -> None:
        """Перестраивает столбчатый график потребления калорий."""

        days_with_records = [
            day for day in days if day.consumed_calories is not None
        ]
        if not days_with_records:
            self._draw_empty_state("Нет данных о питании за выбранный период")
            return

        self.has_data = True
        self.empty_message = ""

        # Формируем все календарные даты периода, чтобы пропуски стали разрывами.
        by_date = {day.diary_date: day for day in days_with_records}
        first_date = start_date or min(by_date)
        last_date = end_date or max(by_date)
        all_dates = _build_date_sequence(first_date, last_date)
        if not all_dates:
            all_dates = sorted(by_date)

        axes = self._prepare_axes()

        positions: list[int] = []
        values: list[float] = []
        colors: list[str] = []
        uncompleted_dates: list[str] = []

        for index, iso_date in enumerate(all_dates):
            day = by_date.get(iso_date)
            if day is None or day.consumed_calories is None:
                continue

            positions.append(index)
            values.append(day.consumed_calories)
            if day.is_completed:
                colors.append(PRIMARY_COLOR)
            else:
                colors.append(PRELIMINARY_COLOR)
                uncompleted_dates.append(_format_short_date(iso_date))

        bar_width = 0.58 if len(all_dates) <= 14 else 0.75
        bars = axes.bar(
            positions,
            values,
            width=bar_width,
            color=colors,
            zorder=3,
        )

        # Подписываем точные значения, пока столбцы не мешают друг другу.
        if len(all_dates) <= 14:
            for bar, value in zip(bars, values):
                axes.annotate(
                    f"{round(value)}",
                    xy=(bar.get_x() + bar.get_width() / 2, value),
                    xytext=(0, 4),
                    textcoords="offset points",
                    ha="center",
                    va="bottom",
                    fontsize=9,
                    color=TEXT_COLOR,
                    fontfamily=FONT_FAMILY,
                )

        tick_indices = _select_tick_indices(len(all_dates), max_ticks=8)
        axes.set_xticks(tick_indices)
        axes.set_xticklabels(
            [_format_short_date(all_dates[i]) for i in tick_indices],
            fontfamily=FONT_FAMILY,
        )
        axes.set_xlim(-0.6, len(all_dates) - 0.4)

        max_value = max(values)
        top_limit = max(max_value * 1.22, 100.0)
        axes.set_ylim(0, top_limit)

        if show_preliminary_note and uncompleted_dates:
            if len(uncompleted_dates) == 1:
                note = f"{uncompleted_dates[0]} — учёт не завершён"
            else:
                note = "Светлые столбцы — учёт питания не завершён"
            axes.set_xlabel(
                note,
                loc="left",
                color=MUTED_TEXT_COLOR,
                fontsize=9,
                labelpad=8,
                fontfamily=FONT_FAMILY,
            )

        self.canvas.draw_idle()


class WeightChartWidget(_BaseChartWidget):
    """Линейный график изменения массы тела по датам взвешиваний."""

    def __init__(self, min_height: int = 230, parent: QWidget | None = None):
        super().__init__(min_height=min_height, parent=parent)
        self.update_chart([])

    def update_chart(self, records: Sequence[WeightRecord]) -> None:
        """Перестраивает график динамики массы тела за период."""

        if not records:
            self._draw_empty_state(
                "Нет данных о взвешиваниях за выбранный период"
            )
            return

        self.has_data = True
        self.empty_message = ""

        sorted_records = sorted(records, key=lambda item: item.record_date)
        first_date = date.fromisoformat(sorted_records[0].record_date)

        # Откладываем смещение в днях, чтобы интервалы между датами были точными.
        x_coords = [
            (date.fromisoformat(item.record_date) - first_date).days
            for item in sorted_records
        ]
        y_values = [item.weight_kg for item in sorted_records]

        axes = self._prepare_axes()
        axes.plot(
            x_coords,
            y_values,
            color=PRIMARY_COLOR,
            linewidth=2.0,
            marker="o",
            markersize=5.5,
            markerfacecolor=PRIMARY_COLOR,
            markeredgecolor=CARD_BG_COLOR,
            markeredgewidth=0.8,
            zorder=3,
        )

        if len(sorted_records) <= 12:
            for x_pos, weight in zip(x_coords, y_values):
                axes.annotate(
                    _format_weight_label(weight),
                    xy=(x_pos, weight),
                    xytext=(0, 7),
                    textcoords="offset points",
                    ha="center",
                    va="bottom",
                    fontsize=9,
                    color=TEXT_COLOR,
                    fontfamily=FONT_FAMILY,
                )

        tick_indices = _select_tick_indices(len(sorted_records), max_ticks=7)
        axes.set_xticks([x_coords[i] for i in tick_indices])
        axes.set_xticklabels(
            [
                _format_short_date(sorted_records[i].record_date)
                for i in tick_indices
            ],
            fontfamily=FONT_FAMILY,
        )

        x_span = x_coords[-1] - x_coords[0]
        x_pad = max(0.5, x_span * 0.08)
        axes.set_xlim(x_coords[0] - x_pad, x_coords[-1] + x_pad)

        min_weight = min(y_values)
        max_weight = max(y_values)
        y_span = max_weight - min_weight
        if y_span < 0.2:
            axes.set_ylim(min_weight - 0.5, max_weight + 0.5)
        else:
            axes.set_ylim(
                min_weight - y_span * 0.25,
                max_weight + y_span * 0.35,
            )

        self.canvas.draw_idle()
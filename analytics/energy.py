"""Расчёт суточного энергетического баланса и статистики питания за период."""

from dataclasses import dataclass
from datetime import date
import math
import sqlite3

from common.energy import get_energy_settings, set_calorie_target


@dataclass(frozen=True)
class DailyEnergyBalance:
    """Показатели энергетического баланса пользователя за один день."""

    diary_date: str
    consumed_calories: float | None
    tdee: float | None
    calorie_target: float | None
    balance: float | None
    remaining_to_target: float | None
    is_completed: bool
    has_records: bool
    is_preliminary: bool


@dataclass(frozen=True)
class PeriodEnergyStats:
    """Агрегированная статистика питания и баланса за выбранный период."""

    start_date: str
    end_date: str
    days: tuple[DailyEnergyBalance, ...]
    average_calories: float | None
    total_balance: float | None
    completed_days_count: int
    balance_days_count: int


def _validate_iso_date(value: str) -> str:
    """Проверяет, что дата передана строго в формате ГГГГ-ММ-ДД."""

    if not isinstance(value, str) or len(value) != 10:
        raise ValueError("Дата должна быть строкой в формате ГГГГ-ММ-ДД")

    try:
        parsed = date.fromisoformat(value)
    except ValueError as error:
        raise ValueError(
            "Некорректная дата; ожидается формат ГГГГ-ММ-ДД"
        ) from error

    if parsed.isoformat() != value:
        raise ValueError("Дата должна быть в формате ГГГГ-ММ-ДД")

    return value


def _validate_positive_number(value: float, field_name: str) -> float:
    """Проверяет, что значение является конечным положительным числом."""

    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{field_name} должно быть числом")

    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise ValueError(
            f"{field_name} должно быть конечным положительным числом"
        )

    return number


def _build_daily_balance(
    diary_date: str,
    consumed_calories: float | None,
    is_completed: bool,
    settings: sqlite3.Row | None,
) -> DailyEnergyBalance:
    """Собирает итоговые показатели дня из потребления и энергопараметров."""

    tdee = float(settings["tdee"]) if (
        settings is not None and settings["tdee"] is not None
    ) else None
    calorie_target = float(settings["calorie_target"]) if (
        settings is not None and settings["calorie_target"] is not None
    ) else None

    has_records = consumed_calories is not None

    balance = (
        consumed_calories - tdee
        if has_records and tdee is not None
        else None
    )
    remaining_to_target = (
        calorie_target - consumed_calories
        if has_records and calorie_target is not None
        else None
    )
    is_preliminary = balance is not None and not is_completed

    return DailyEnergyBalance(
        diary_date=diary_date,
        consumed_calories=consumed_calories,
        tdee=tdee,
        calorie_target=calorie_target,
        balance=balance,
        remaining_to_target=remaining_to_target,
        is_completed=is_completed,
        has_records=has_records,
        is_preliminary=is_preliminary,
    )


def get_daily_energy_balance(
    connection: sqlite3.Connection,
    user_id: int,
    selected_date: str,
) -> DailyEnergyBalance:
    """Возвращает показатели энергетического баланса за выбранную дату."""

    selected_date = _validate_iso_date(selected_date)

    row = connection.execute(
        """
        SELECT
            d.is_completed,
            COUNT(f.id) AS record_count,
            SUM(f.calories_per_100g * f.weight_g / 100.0) AS consumed_calories
        FROM diary_days AS d
        LEFT JOIN food_records AS f ON f.day_id = d.id
        WHERE d.user_id = ? AND d.diary_date = ?
        GROUP BY d.id, d.is_completed
        """,
        (user_id, selected_date),
    ).fetchone()

    if row is None or row["record_count"] == 0:
        consumed_calories = None
        is_completed = False
    else:
        consumed_calories = float(row["consumed_calories"])
        is_completed = bool(row["is_completed"])

    settings = get_energy_settings(connection, user_id, selected_date)

    return _build_daily_balance(
        diary_date=selected_date,
        consumed_calories=consumed_calories,
        is_completed=is_completed,
        settings=settings,
    )


def get_period_energy_stats(
    connection: sqlite3.Connection,
    user_id: int,
    start_date: str,
    end_date: str,
) -> PeriodEnergyStats:
    """Рассчитывает статистику потребления и баланса за период включительно."""

    start_date = _validate_iso_date(start_date)
    end_date = _validate_iso_date(end_date)

    if start_date > end_date:
        raise ValueError("Начальная дата периода не может быть позже конечной")

    # INNER JOIN отсекает дни без записей: пропуск не равен нулевому питанию.
    rows = connection.execute(
        """
        SELECT
            d.diary_date,
            d.is_completed,
            SUM(f.calories_per_100g * f.weight_g / 100.0) AS consumed_calories
        FROM diary_days AS d
        JOIN food_records AS f ON f.day_id = d.id
        WHERE d.user_id = ?
          AND d.diary_date >= ?
          AND d.diary_date <= ?
        GROUP BY d.id, d.diary_date, d.is_completed
        ORDER BY d.diary_date ASC
        """,
        (user_id, start_date, end_date),
    ).fetchall()

    days: list[DailyEnergyBalance] = []
    for row in rows:
        diary_date = row["diary_date"]
        settings = get_energy_settings(connection, user_id, diary_date)
        days.append(
            _build_daily_balance(
                diary_date=diary_date,
                consumed_calories=float(row["consumed_calories"]),
                is_completed=bool(row["is_completed"]),
                settings=settings,
            )
        )

    # Среднее потребление — только по завершённым дням с записями.
    completed_days = [day for day in days if day.is_completed]
    average_calories = (
        sum(day.consumed_calories for day in completed_days)
        / len(completed_days)
        if completed_days
        else None
    )

    # Суммарный баланс — только по завершённым дням с известным TDEE.
    balance_days = [
        day for day in completed_days if day.balance is not None
    ]
    total_balance = (
        sum(day.balance for day in balance_days)
        if balance_days
        else None
    )

    return PeriodEnergyStats(
        start_date=start_date,
        end_date=end_date,
        days=tuple(days),
        average_calories=average_calories,
        total_balance=total_balance,
        completed_days_count=len(completed_days),
        balance_days_count=len(balance_days),
    )


def update_calorie_target(
    connection: sqlite3.Connection,
    user_id: int,
    target: float,
    effective_date: str | None = None,
) -> float:
    """Сохраняет новую суточную цель питания в транзакции."""

    valid_target = _validate_positive_number(target, "Цель питания")
    target_date = (
        date.today().isoformat()
        if effective_date is None
        else _validate_iso_date(effective_date)
    )

    with connection:
        set_calorie_target(connection, user_id, target_date, valid_target)

    return valid_target
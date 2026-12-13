"""Учёт массы тела, целевого веса и анализ прогресса за период."""

from dataclasses import dataclass
from datetime import date
import math
import sqlite3

from common.energy import recalculate_tdee


class DuplicateWeightRecordError(ValueError):
    """Ошибка попытки добавить второе взвешивание на ту же дату."""

    def __init__(self, record_date: str, existing_weight_kg: float):
        super().__init__(
            f"Запись взвешивания за {record_date} уже существует"
        )
        self.record_date = record_date
        self.existing_weight_kg = existing_weight_kg


@dataclass(frozen=True)
class WeightRecord:
    """Одна запись взвешивания пользователя."""

    id: int
    user_id: int
    record_date: str
    weight_kg: float


@dataclass(frozen=True)
class WeightProgress:
    """Показатели динамики массы тела за выбранный период."""

    start_date: str
    end_date: str
    records: tuple[WeightRecord, ...]
    current_weight: float | None
    current_weight_date: str | None
    target_weight: float | None
    period_change: float | None
    difference_to_target: float | None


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


def _resolve_today(today: str | None) -> str:
    """Возвращает текущую дату в формате ГГГГ-ММ-ДД."""

    if today is None:
        return date.today().isoformat()
    return _validate_iso_date(today)


def _row_to_weight_record(row: sqlite3.Row) -> WeightRecord:
    """Преобразует строку таблицы weight_records в WeightRecord."""

    return WeightRecord(
        id=int(row["id"]),
        user_id=int(row["user_id"]),
        record_date=str(row["record_date"]),
        weight_kg=float(row["weight_kg"]),
    )


def get_weight_record_by_date(
    connection: sqlite3.Connection,
    user_id: int,
    record_date: str,
) -> WeightRecord | None:
    """Возвращает взвешивание пользователя за конкретную дату или None."""

    record_date = _validate_iso_date(record_date)

    row = connection.execute(
        """
        SELECT id, user_id, record_date, weight_kg
        FROM weight_records
        WHERE user_id = ? AND record_date = ?
        """,
        (user_id, record_date),
    ).fetchone()

    return _row_to_weight_record(row) if row is not None else None


def get_current_weight(
    connection: sqlite3.Connection,
    user_id: int,
) -> WeightRecord | None:
    """Возвращает последнее по дате сохранённое взвешивание пользователя."""

    row = connection.execute(
        """
        SELECT id, user_id, record_date, weight_kg
        FROM weight_records
        WHERE user_id = ?
        ORDER BY record_date DESC
        LIMIT 1
        """,
        (user_id,),
    ).fetchone()

    return _row_to_weight_record(row) if row is not None else None


def get_weight_records(
    connection: sqlite3.Connection,
    user_id: int,
    start_date: str | None = None,
    end_date: str | None = None,
    descending: bool = False,
) -> list[WeightRecord]:
    """Возвращает список взвешиваний пользователя с фильтром по периоду."""

    conditions = ["user_id = ?"]
    params: list[object] = [user_id]

    if start_date is not None:
        start_date = _validate_iso_date(start_date)
        conditions.append("record_date >= ?")
        params.append(start_date)

    if end_date is not None:
        end_date = _validate_iso_date(end_date)
        conditions.append("record_date <= ?")
        params.append(end_date)

    if start_date is not None and end_date is not None:
        if start_date > end_date:
            raise ValueError(
                "Начальная дата периода не может быть позже конечной"
            )

    order = "DESC" if descending else "ASC"
    where_clause = " AND ".join(conditions)

    rows = connection.execute(
        f"""
        SELECT id, user_id, record_date, weight_kg
        FROM weight_records
        WHERE {where_clause}
        ORDER BY record_date {order}
        """,
        tuple(params),
    ).fetchall()

    return [_row_to_weight_record(row) for row in rows]


def add_weight_record(
    connection: sqlite3.Connection,
    user_id: int,
    record_date: str,
    weight_kg: float,
    replace_existing: bool = False,
    today: str | None = None,
) -> WeightRecord:
    """Добавляет взвешивание и пересчитывает TDEE с сегодняшней даты."""

    effective_date = _resolve_today(today)
    record_date = _validate_iso_date(record_date)
    if record_date > effective_date:
        raise ValueError("Дата взвешивания не может быть в будущем")

    valid_weight = _validate_positive_number(weight_kg, "Масса тела")

    existing = get_weight_record_by_date(connection, user_id, record_date)
    if existing is not None and not replace_existing:
        raise DuplicateWeightRecordError(record_date, existing.weight_kg)

    with connection:
        if existing is not None:
            connection.execute(
                """
                UPDATE weight_records
                SET weight_kg = ?
                WHERE id = ? AND user_id = ?
                """,
                (valid_weight, existing.id, user_id),
            )
            record_id = existing.id
        else:
            cursor = connection.execute(
                """
                INSERT INTO weight_records (user_id, record_date, weight_kg)
                VALUES (?, ?, ?)
                """,
                (user_id, record_date, valid_weight),
            )
            record_id = int(cursor.lastrowid)

        # Новый TDEE всегда действует с сегодняшней даты, прошлое не меняем.
        recalculate_tdee(connection, user_id, effective_date)

    return WeightRecord(
        id=record_id,
        user_id=user_id,
        record_date=record_date,
        weight_kg=valid_weight,
    )


def update_weight_record(
    connection: sqlite3.Connection,
    user_id: int,
    record_id: int,
    record_date: str,
    weight_kg: float,
    replace_existing: bool = False,
    today: str | None = None,
) -> WeightRecord:
    """Обновляет существующее взвешивание текущего пользователя."""

    effective_date = _resolve_today(today)
    record_date = _validate_iso_date(record_date)
    if record_date > effective_date:
        raise ValueError("Дата взвешивания не может быть в будущем")

    valid_weight = _validate_positive_number(weight_kg, "Масса тела")

    current = connection.execute(
        """
        SELECT id
        FROM weight_records
        WHERE id = ? AND user_id = ?
        """,
        (record_id, user_id),
    ).fetchone()
    if current is None:
        raise ValueError("Запись взвешивания не найдена")

    conflict = connection.execute(
        """
        SELECT id, weight_kg
        FROM weight_records
        WHERE user_id = ? AND record_date = ? AND id != ?
        """,
        (user_id, record_date, record_id),
    ).fetchone()
    if conflict is not None and not replace_existing:
        raise DuplicateWeightRecordError(
            record_date, float(conflict["weight_kg"])
        )

    with connection:
        if conflict is not None:
            connection.execute(
                "DELETE FROM weight_records WHERE id = ? AND user_id = ?",
                (conflict["id"], user_id),
            )

        connection.execute(
            """
            UPDATE weight_records
            SET record_date = ?, weight_kg = ?
            WHERE id = ? AND user_id = ?
            """,
            (record_date, valid_weight, record_id, user_id),
        )
        recalculate_tdee(connection, user_id, effective_date)

    return WeightRecord(
        id=record_id,
        user_id=user_id,
        record_date=record_date,
        weight_kg=valid_weight,
    )


def delete_weight_record(
    connection: sqlite3.Connection,
    user_id: int,
    record_id: int,
    today: str | None = None,
) -> None:
    """Удаляет взвешивание текущего пользователя и пересчитывает TDEE."""

    effective_date = _resolve_today(today)

    with connection:
        cursor = connection.execute(
            "DELETE FROM weight_records WHERE id = ? AND user_id = ?",
            (record_id, user_id),
        )
        if cursor.rowcount == 0:
            raise ValueError("Запись взвешивания не найдена")

        recalculate_tdee(connection, user_id, effective_date)


def get_target_weight(
    connection: sqlite3.Connection,
    user_id: int,
) -> float | None:
    """Возвращает целевую массу тела пользователя или None."""

    row = connection.execute(
        "SELECT target_weight FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if row is None:
        raise ValueError("Пользователь не найден")

    return (
        float(row["target_weight"])
        if row["target_weight"] is not None
        else None
    )


def update_target_weight(
    connection: sqlite3.Connection,
    user_id: int,
    target_weight: float | None,
) -> float | None:
    """Обновляет или очищает целевую массу тела текущего пользователя."""

    valid_target = (
        None
        if target_weight is None
        else _validate_positive_number(target_weight, "Целевая масса тела")
    )

    with connection:
        cursor = connection.execute(
            "UPDATE users SET target_weight = ? WHERE id = ?",
            (valid_target, user_id),
        )
        if cursor.rowcount == 0:
            raise ValueError("Пользователь не найден")

    return valid_target


def get_weight_progress(
    connection: sqlite3.Connection,
    user_id: int,
    start_date: str,
    end_date: str,
) -> WeightProgress:
    """Рассчитывает историю и показатели прогресса массы тела за период."""

    start_date = _validate_iso_date(start_date)
    end_date = _validate_iso_date(end_date)
    if start_date > end_date:
        raise ValueError("Начальная дата периода не может быть позже конечной")

    records = get_weight_records(
        connection,
        user_id,
        start_date=start_date,
        end_date=end_date,
        descending=False,
    )
    current = get_current_weight(connection, user_id)
    target_weight = get_target_weight(connection, user_id)

    current_weight = current.weight_kg if current is not None else None
    current_weight_date = current.record_date if current is not None else None

    # Для расчёта изменения за период нужно минимум два измерения.
    period_change = (
        records[-1].weight_kg - records[0].weight_kg
        if len(records) >= 2
        else None
    )

    # Положительное значение означает, что текущая масса выше целевой.
    difference_to_target = (
        current_weight - target_weight
        if current_weight is not None and target_weight is not None
        else None
    )

    return WeightProgress(
        start_date=start_date,
        end_date=end_date,
        records=tuple(records),
        current_weight=current_weight,
        current_weight_date=current_weight_date,
        target_weight=target_weight,
        period_change=period_change,
        difference_to_target=difference_to_target,
    )
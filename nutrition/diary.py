from datetime import date
from sqlite3 import Connection, Row

from common.constants import MEAL_TYPES
from nutrition.calculations import calculate_calories


def _validate_date(selected_date: str) -> None:
    """Проверяет формат даты и отсутствие будущей даты."""

    try:
        parsed_date = date.fromisoformat(selected_date)
    except ValueError:
        raise ValueError("Некорректная дата") from None

    if parsed_date.isoformat() != selected_date:
        raise ValueError("Дата должна иметь формат ГГГГ-ММ-ДД")

    if parsed_date > date.today():
        raise ValueError("Нельзя вести дневник за будущую дату")


def get_diary_day(connection: Connection, user_id: int,
                  selected_date: str) -> Row | None:
    """Возвращает день дневника или None, если он ещё не создан."""

    _validate_date(selected_date)

    return connection.execute(
        """
        SELECT id, user_id, diary_date, is_completed
        FROM diary_days
        WHERE user_id = ? AND diary_date = ?
        """,
        (user_id, selected_date)
    ).fetchone()


def _get_or_create_day(connection: Connection, user_id: int,
                       selected_date: str) -> int:
    """Возвращает идентификатор существующего или нового дня."""

    day = get_diary_day(connection, user_id, selected_date)

    if day is not None:
        return day["id"]

    cursor = connection.execute(
        """
        INSERT INTO diary_days (user_id, diary_date)
        VALUES (?, ?)
        """,
        (user_id, selected_date)
    )

    return cursor.lastrowid


def get_food_records(connection: Connection, user_id: int,
                     selected_date: str) -> list[Row]:
    """Возвращает записи питания пользователя за выбранную дату."""

    _validate_date(selected_date)

    return connection.execute(
        """
        SELECT food_records.*
        FROM food_records
        JOIN diary_days ON food_records.day_id = diary_days.id
        WHERE diary_days.user_id = ?
            AND diary_days.diary_date = ?
        ORDER BY food_records.id
        """,
        (user_id, selected_date)
    ).fetchall()


def add_food_record(connection: Connection, user_id: int,
                    selected_date: str, product_id: int,
                    weight_g: float, meal_type: str) -> int:
    """Добавляет порцию в дневник и возвращает идентификатор записи."""

    _validate_date(selected_date)

    if meal_type not in MEAL_TYPES:
        raise ValueError("Неизвестный тип приёма пищи")

    product = connection.execute(
        """
        SELECT id, product_name, calories_per_100g
        FROM products
        WHERE id = ? AND (user_id IS NULL OR user_id = ?)
        """,
        (product_id, user_id)
    ).fetchone()

    if product is None:
        raise ValueError("Продукт не найден или недоступен")

    # Проверяем допустимость калорийности и массы порции.
    calculate_calories(product["calories_per_100g"], weight_g)

    day_id = _get_or_create_day(connection, user_id, selected_date)

    # Сохраняем название и калорийность на момент добавления.
    cursor = connection.execute(
        """
        INSERT INTO food_records
            (day_id, product_id, product_name,
             calories_per_100g, weight_g, meal_type)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (
            day_id,
            product["id"],
            product["product_name"],
            product["calories_per_100g"],
            weight_g,
            meal_type
        )
    )

    # После изменения питания день требует повторного завершения.
    connection.execute(
        "UPDATE diary_days SET is_completed = 0 WHERE id = ?",
        (day_id,)
    )

    return cursor.lastrowid


def get_meal_totals(connection: Connection, user_id: int,
                    selected_date: str) -> dict[str, float]:
    """Возвращает суммарную калорийность каждого приёма пищи."""

    totals = {meal: 0.0 for meal in MEAL_TYPES}

    for record in get_food_records(connection, user_id, selected_date):
        calories = calculate_calories(
            record["calories_per_100g"],
            record["weight_g"]
        )

        totals[record["meal_type"]] += calories

    return totals


def get_daily_total(connection: Connection, user_id: int,
                    selected_date: str) -> float:
    """Возвращает суммарную калорийность питания за выбранный день."""

    totals = get_meal_totals(connection, user_id, selected_date)

    return sum(totals.values())


def _get_owned_record(connection: Connection, user_id: int,
                      record_id: int) -> Row:
    """Получает запись питания только при наличии доступа к ней."""

    record = connection.execute(
        """
        SELECT food_records.*
        FROM food_records
        JOIN diary_days ON food_records.day_id = diary_days.id
        WHERE food_records.id = ? AND diary_days.user_id = ?
        """,
        (record_id, user_id)
    ).fetchone()

    if record is None:
        raise ValueError("Запись питания не найдена или недоступна")

    return record


def update_food_record(connection: Connection, user_id: int,
                       record_id: int, weight_g: float,
                       meal_type: str) -> None:
    """Изменяет массу и приём пищи, сохраняя историю продукта."""

    record = _get_owned_record(connection, user_id, record_id)

    if meal_type not in MEAL_TYPES:
        raise ValueError("Неизвестный тип приёма пищи")

    calculate_calories(record["calories_per_100g"], weight_g)

    connection.execute(
        """
        UPDATE food_records
        SET weight_g = ?, meal_type = ?
        WHERE id = ?
        """,
        (weight_g, meal_type, record_id)
    )

    connection.execute(
        "UPDATE diary_days SET is_completed = 0 WHERE id = ?",
        (record["day_id"],)
    )


def delete_food_record(connection: Connection, user_id: int,
                       record_id: int) -> None:
    """Удаляет собственную запись и сбрасывает статус дня."""

    record = _get_owned_record(connection, user_id, record_id)

    connection.execute(
        "DELETE FROM food_records WHERE id = ?",
        (record_id,)
    )

    connection.execute(
        "UPDATE diary_days SET is_completed = 0 WHERE id = ?",
        (record["day_id"],)
    )


def set_day_completed(connection: Connection, user_id: int,
                      selected_date: str, completed: bool) -> None:
    """Завершает день или отменяет его завершение."""

    day = get_diary_day(connection, user_id, selected_date)

    if day is None:
        raise ValueError("День дневника не найден")

    if completed:
        record = connection.execute(
            "SELECT 1 FROM food_records WHERE day_id = ? LIMIT 1",
            (day["id"],)
        ).fetchone()

        if record is None:
            raise ValueError("Нельзя завершить день без записей питания")

    connection.execute(
        "UPDATE diary_days SET is_completed = ? WHERE id = ?",
        (int(completed), day["id"])
    )
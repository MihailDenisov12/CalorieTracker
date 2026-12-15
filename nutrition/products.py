from math import isfinite
from sqlite3 import Connection, Row


def _validate_product(product_name: str, calories_per_100g: float) -> str:
    """Проверяет данные продукта и возвращает очищенное название."""

    product_name = product_name.strip()

    if not product_name:
        raise ValueError("Название продукта не должно быть пустым")

    if not isfinite(calories_per_100g) or calories_per_100g < 0:
        raise ValueError("Калорийность должна быть конечным неотрицательным числом")

    return product_name


def get_products(connection: Connection, user_id: int, search: str = "") -> list[Row]:
    """Возвращает встроенные и личные продукты с учётом поиска."""

    rows = connection.execute(
        """
        SELECT id, user_id, product_name, calories_per_100g
        FROM products
        WHERE user_id IS NULL OR user_id = ?
        """,
        (user_id,)
    ).fetchall()

    search = search.strip().casefold()

    # Поиск без учёта регистра, в том числе для кириллицы.
    result = [
        row for row in rows
        if search in row["product_name"].casefold()
    ]

    return sorted(
        result,
        key=lambda row: (row["product_name"].casefold(), row["id"])
    )


def add_product(connection: Connection, user_id: int, product_name: str, calories_per_100g: float) -> int:
    """Добавляет личный продукт и возвращает его идентификатор."""

    product_name = _validate_product(product_name, calories_per_100g)

    cursor = connection.execute(
        """
        INSERT INTO products (user_id, product_name, calories_per_100g)
        VALUES (?, ?, ?)
        """,
        (user_id, product_name, calories_per_100g)
    )

    return cursor.lastrowid


def update_product(connection: Connection, user_id: int, product_id: int, product_name: str, calories_per_100g: float) -> None:
    """Изменяет только продукт, принадлежащий пользователю."""

    product_name = _validate_product(product_name, calories_per_100g)

    cursor = connection.execute(
        """
        UPDATE products
        SET product_name = ?, calories_per_100g = ?
        WHERE id = ? AND user_id = ?
        """,
        (product_name, calories_per_100g, product_id, user_id)
    )

    if cursor.rowcount == 0:
        raise ValueError("Продукт не найден или недоступен для редактирования")


def delete_product(connection: Connection, user_id: int, product_id: int) -> None:
    """Удаляет только продукт, принадлежащий пользователю."""

    cursor = connection.execute(
        "DELETE FROM products WHERE id = ? AND user_id = ?",
        (product_id, user_id)
    )

    if cursor.rowcount == 0:
        raise ValueError("Продукт не найден или недоступен для удаления")
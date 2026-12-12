import sqlite3
import pytest

from contextlib import closing
from database.connection import (
    get_connection,
    initialize_database,
    seed_database
)

def test_tables_created(test_connection):
    """Проверяет наличие всех шести таблиц."""

    rows = test_connection.execute(
        "SELECT name FROM sqlite_master WHERE type = ?",
        ("table",)
    ).fetchall()

    tables = {row["name"] for row in rows}

    expected_tables = {
        "users",
        "products",
        "diary_days",
        "food_records",
        "weight_records",
        "energy_settings"
    }

    assert tables == expected_tables


def test_negative_calories(test_connection):
    """Проверяет запрет отрицательной калорийности."""

    with pytest.raises(sqlite3.IntegrityError):
        test_connection.execute(
            """
            INSERT INTO products
                (product_name, calories_per_100g)
            VALUES (?, ?)
            """,
            ("Тестовый продукт", -100)
        )


def test_foreign_key(test_connection):
    """Проверяет запрет ссылки на несуществующего пользователя."""

    with pytest.raises(sqlite3.IntegrityError):
        test_connection.execute(
            """
            INSERT INTO products
                (user_id, product_name, calories_per_100g)
            VALUES (?, ?, ?)
            """,
            (999, "Тестовый продукт", 100)
        )


def test_unique_diary_day(test_connection):
    """Проверяет уникальность даты дневника для пользователя."""

    test_connection.execute(
        """
        INSERT INTO users (id, login, password_hash)
        VALUES (?, ?, ?)
        """,
        (1, "test", "dummy_hash")
    )

    test_connection.execute(
        """
        INSERT INTO diary_days (user_id, diary_date)
        VALUES (?, ?)
        """,
        (1, "2026-12-01")
    )

    with pytest.raises(sqlite3.IntegrityError):
        test_connection.execute(
            """
            INSERT INTO diary_days (user_id, diary_date)
            VALUES (?, ?)
            """,
            (1, "2026-12-01")
        )

def test_seed_database(tmp_path):
    """Проверяет отсутствие дубликатов при повторном заполнении справочника."""

    db_path = tmp_path / "test_seed.db"

    initialize_database(db_path)

    seed_database(db_path)
    seed_database(db_path)

    with closing(get_connection(db_path)) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM products WHERE user_id IS NULL"
        ).fetchone()[0]

    assert count == 19


def create_sample_records(connection):
    """Создаёт связанные записи для проверки удаления и истории."""

    connection.execute(
        """
        INSERT INTO users (id, login, password_hash)
        VALUES (1, 'test', 'dummy_hash')
        """
    )

    connection.execute(
        """
        INSERT INTO products
            (id, user_id, product_name, calories_per_100g)
        VALUES (1, 1, 'Котлеты', 165)
        """
    )

    connection.execute(
        """
        INSERT INTO diary_days
            (id, user_id, diary_date)
        VALUES (1, 1, '2026-12-01')
        """
    )

    connection.execute(
        """
        INSERT INTO food_records
            (id, day_id, product_id, product_name,
             calories_per_100g, weight_g, meal_type)
        VALUES (1, 1, 1, 'Котлеты', 165, 250, 'lunch')
        """
    )

    connection.commit()


def test_product_history(test_connection):
    """Проверяет сохранение истории при изменении и удалении продукта."""

    create_sample_records(test_connection)

    test_connection.execute(
        """
        UPDATE products
        SET calories_per_100g = 180
        WHERE id = 1
        """
    )

    record = test_connection.execute(
        "SELECT * FROM food_records WHERE id = 1"
    ).fetchone()

    # Изменение справочника не должно менять прежнюю запись дневника.
    assert record["calories_per_100g"] == 165

    test_connection.execute(
        "DELETE FROM products WHERE id = 1"
    )

    record = test_connection.execute(
        "SELECT * FROM food_records WHERE id = 1"
    ).fetchone()

    assert record is not None
    assert record["product_id"] is None
    assert record["product_name"] == "Котлеты"
    assert record["calories_per_100g"] == 165
    assert record["weight_g"] == 250

def test_diary_cascade_delete(test_connection):
    """Проверяет каскадное удаление записей питания вместе с днём."""

    create_sample_records(test_connection)

    test_connection.execute(
        "DELETE FROM diary_days WHERE id = 1"
    )

    record = test_connection.execute(
        "SELECT * FROM food_records WHERE id = 1"
    ).fetchone()

    assert record is None

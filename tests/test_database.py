import sqlite3

import pytest


def test_tables_created(test_connection):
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

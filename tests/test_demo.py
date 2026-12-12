from contextlib import closing

from common.demo import create_demo_context
from database.connection import (
    get_connection,
    initialize_database
)


def test_demo_data(tmp_path):
    """Проверяет заполнение демонстрационной базы данных."""

    db_path = tmp_path / "demo.db"
    context = create_demo_context(db_path)

    assert context.login == "test"
    assert context.db_path == db_path

    with closing(get_connection(db_path)) as connection:
        user = connection.execute(
            "SELECT * FROM users WHERE id = ?",
            (context.user_id,)
        ).fetchone()

        assert user is not None
        assert user["login"] == "test"
        assert user["age"] == 30

        # Проверяем количество созданных записей
        expected_counts = {
            "users": 1,
            "products": 19,
            "diary_days": 7,
            "food_records": 38,
            "weight_records": 3,
            "energy_settings": 2
        }

        # Названия таблиц берутся только из заранее заданного словаря.
        for table_name, expected_count in expected_counts.items():
            count = connection.execute(
                f"SELECT COUNT(*) FROM {table_name}"
            ).fetchone()[0]

            assert count == expected_count

        # Проверяем наличие шести завершённых дней
        completed_count = connection.execute(
            """
            SELECT COUNT(*)
            FROM diary_days
            WHERE is_completed = 1
            """
        ).fetchone()[0]

        assert completed_count == 6


def test_demo_database_isolation(tmp_path):
    """Проверяет независимость демонстрационной и другой базы."""

    empty_db_path = tmp_path / "empty.db"
    demo_db_path = tmp_path / "demo.db"

    initialize_database(empty_db_path)
    create_demo_context(demo_db_path)

    with closing(get_connection(empty_db_path)) as connection:
        count = connection.execute(
            "SELECT COUNT(*) FROM users"
        ).fetchone()[0]

        assert count == 0

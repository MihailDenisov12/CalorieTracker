import sqlite3

from pathlib import Path
from contextlib import closing


# Пути относительно модуля, а не текущей рабочей папки.
DATABASE_PATH = Path(__file__).parent / "calorie_tracker.db"
SCHEMA_PATH = Path(__file__).parent / "schema.sql"
SEED_PATH = Path(__file__).parent / "seed.sql"


def get_connection(db_path=DATABASE_PATH):
    """Открывает соединение с указанной базой данных."""

    connection = sqlite3.connect(db_path)

    # Проверка внешних ключей включается для каждого соединения.
    connection.execute("PRAGMA foreign_keys = ON")
    # Доступ к полям результата по их названиям.
    connection.row_factory = sqlite3.Row

    return connection


def initialize_database(db_path=DATABASE_PATH):
    """Создаёт отсутствующие таблицы, сохраняя существующие данные."""

    with closing(get_connection(db_path)) as connection:
        schema = SCHEMA_PATH.read_text(encoding="utf-8")

        # Выполняем всю схему в одной транзакции.
        connection.executescript(
            "BEGIN;\n" + schema + "\nCOMMIT;"
        )


def seed_database(db_path=DATABASE_PATH):
    """Добавляет отсутствующие встроенные продукты из seed.sql."""

    with closing(get_connection(db_path)) as connection:
        seed = SEED_PATH.read_text(encoding="utf-8")

        connection.executescript(
            "BEGIN;\n" + seed + "\nCOMMIT;"
        )

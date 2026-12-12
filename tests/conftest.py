import pytest

from contextlib import closing
from database.connection import get_connection, initialize_database


@pytest.fixture
def test_connection(tmp_path):
    """Подготавливает соединение с чистой тестовой БД."""

    # Каждый тест получает отдельную временную базу.
    db_path = tmp_path / "test_calorie_tracker.db"

    initialize_database(db_path)

    with closing(get_connection(db_path)) as connection:
        # После теста выход из with автоматически закрывает соединение.
        yield connection

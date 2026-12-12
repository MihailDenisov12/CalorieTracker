import pytest

from contextlib import closing
from database.connection import get_connection, initialize_database


@pytest.fixture
def test_connection(tmp_path):
    db_path = tmp_path / "test_calorie_tracker.db"

    initialize_database(db_path)

    with closing(get_connection(db_path)) as connection:
        yield connection

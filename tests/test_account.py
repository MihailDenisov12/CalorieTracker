import sqlite3
from contextlib import closing

import pytest

from account.auth import AuthError, authenticate, register_user
from account.profile import load_profile, save_profile
from database.connection import get_connection, initialize_database


@pytest.fixture
def db_path(tmp_path):
    path = tmp_path / "account.db"
    initialize_database(path)
    return path


def test_register_and_login(db_path):
    user_id = register_user(db_path, "anna", "secret", "secret")
    assert authenticate(db_path, "anna", "secret") == (user_id, "anna")
    with closing(get_connection(db_path)) as connection:
        row = connection.execute("SELECT password_hash FROM users").fetchone()
    assert row[0] != "secret"


@pytest.mark.parametrize("login, password, confirmation", [
    ("", "a", "a"), ("anna", "", ""), ("anna", "a", "b"),
])
def test_invalid_registration(db_path, login, password, confirmation):
    with pytest.raises(AuthError):
        register_user(db_path, login, password, confirmation)
    with closing(get_connection(db_path)) as connection:
        assert connection.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0


def test_duplicate_and_wrong_password(db_path):
    register_user(db_path, "anna", "secret", "secret")
    with pytest.raises(AuthError):
        register_user(db_path, "anna", "other", "other")
    with pytest.raises(AuthError):
        authenticate(db_path, "anna", "wrong")


def test_incomplete_profile(db_path):
    user_id = register_user(db_path, "anna", "secret", "secret")
    assert save_profile(db_path, user_id, None, 20, None, None) is None
    assert load_profile(db_path, user_id)["age"] == 20

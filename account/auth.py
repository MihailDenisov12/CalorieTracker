"""Регистрация и авторизация без привязки к интерфейсу."""
import sqlite3
from contextlib import closing

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from database.connection import get_connection

_hasher = PasswordHasher()


class AuthError(Exception):
    """Ошибка с сообщением, которое можно показать пользователю."""


def register_user(db_path, login, password, confirmation):
    """Создаёт пользователя и возвращает его id."""
    login = login.strip()
    if not login or not password or not confirmation:
        raise AuthError("Заполните все поля.")
    if password != confirmation:
        raise AuthError("Пароли не совпадают.")
    try:
        with closing(get_connection(db_path)) as connection:
            with connection:
                cursor = connection.execute(
                    "INSERT INTO users (login, password_hash) VALUES (?, ?)",
                    (login, _hasher.hash(password)),
                )
            return cursor.lastrowid
    except sqlite3.IntegrityError as error:
        if "UNIQUE" in str(error):
            raise AuthError("Такой логин уже занят.") from error
        raise AuthError("Не удалось сохранить пользователя.") from error
    except sqlite3.Error as error:
        raise AuthError("Ошибка базы данных.") from error


def authenticate(db_path, login, password):
    """Возвращает (id, login) при верной паре логин/пароль."""
    login = login.strip()
    if not login or not password:
        raise AuthError("Введите логин и пароль.")
    try:
        with closing(get_connection(db_path)) as connection:
            user = connection.execute(
                "SELECT id, login, password_hash FROM users WHERE login = ?",
                (login,),
            ).fetchone()
    except sqlite3.Error as error:
        raise AuthError("Ошибка базы данных.") from error
    if user is not None:
        try:
            _hasher.verify(user["password_hash"], password)
            return user["id"], user["login"]
        except (VerificationError, InvalidHashError):
            pass
    raise AuthError("Неверный логин или пароль.")

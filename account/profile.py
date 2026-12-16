"""Чтение и сохранение профиля пользователя."""
from contextlib import closing
from datetime import date

from common.constants import ACTIVITY_FACTORS, SEX_TYPES
from common.energy import get_energy_settings, recalculate_tdee
from database.connection import get_connection


def load_profile(db_path, user_id):
    """Возвращает профиль, последний вес и действующий TDEE."""
    today = date.today().isoformat()
    with closing(get_connection(db_path)) as connection:
        user = connection.execute(
            "SELECT sex, age, height_cm, activity_level "
            "FROM users WHERE id = ?",
            (user_id,),
        ).fetchone()
        if user is None:
            raise ValueError("Пользователь не найден.")
        weight = connection.execute(
            "SELECT weight_kg FROM weight_records "
            "WHERE user_id = ? AND record_date <= ? "
            "ORDER BY record_date DESC LIMIT 1",
            (user_id, today),
        ).fetchone()
        energy = get_energy_settings(connection, user_id, today)
    profile = dict(user)
    profile["weight_kg"] = weight["weight_kg"] if weight else None
    profile["tdee"] = energy["tdee"] if energy else None
    return profile


def save_profile(db_path, user_id, sex, age, height_cm, activity_level):
    """Сохраняет профиль и пересчитывает TDEE одной транзакцией.

    None означает «не указано». Возвращает TDEE или None.
    """
    if sex is not None and sex not in SEX_TYPES:
        raise ValueError("Неизвестное значение пола.")
    if activity_level is not None and activity_level not in ACTIVITY_FACTORS:
        raise ValueError("Неизвестный уровень активности.")
    if age is not None and not 1 <= age <= 120:
        raise ValueError("Возраст должен быть от 1 до 120 лет.")
    if height_cm is not None and not 50 <= height_cm <= 260:
        raise ValueError("Рост должен быть от 50 до 260 см.")
    with closing(get_connection(db_path)) as connection:
        with connection:
            cursor = connection.execute(
                "UPDATE users SET sex = ?, age = ?, height_cm = ?, "
                "activity_level = ? WHERE id = ?",
                (sex, age, height_cm, activity_level, user_id),
            )
            if cursor.rowcount != 1:
                raise ValueError("Пользователь не найден.")
            return recalculate_tdee(
                connection, user_id, date.today().isoformat()
            )

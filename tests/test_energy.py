import pytest

from common.energy import (
    calculate_bmr,
    get_energy_settings,
    recalculate_tdee,
    set_calorie_target
)


def test_bmr():
    """Проверяет обе формулы основного обмена."""

    assert calculate_bmr("male", 30, 170, 70) == 1617.5
    assert calculate_bmr("female", 30, 170, 70) == 1451.5


def create_energy_user(connection):
    """Создаёт пользователя с заполненным профилем и взвешиванием."""

    connection.execute(
        """
        INSERT INTO users (id, login, password_hash, sex, age,
                           height_cm, activity_level)
        VALUES (1, 'test', 'dummy_hash', 'male', 30, 170, 'light')
        """
    )
    connection.execute(
        """
        INSERT INTO weight_records (user_id, record_date, weight_kg)
        VALUES (1, '2026-12-01', 70)
        """
    )


def test_tdee_history(test_connection):
    """Проверяет пересчёт расхода без изменения истории и цели."""

    create_energy_user(test_connection)
    set_calorie_target(test_connection, 1, "2026-12-01", 2000)

    old_tdee = recalculate_tdee(test_connection, 1, "2026-12-01")
    assert old_tdee == pytest.approx(2224.0625)

    test_connection.execute(
        """
        INSERT INTO weight_records (user_id, record_date, weight_kg)
        VALUES (1, '2026-12-05', 69)
        """
    )

    new_tdee = recalculate_tdee(test_connection, 1, "2026-12-05")
    assert new_tdee == pytest.approx(2210.3125)

    old = get_energy_settings(test_connection, 1, "2026-12-04")
    new = get_energy_settings(test_connection, 1, "2026-12-05")

    assert old["tdee"] == pytest.approx(old_tdee)
    assert new["tdee"] == pytest.approx(new_tdee)
    assert new["calorie_target"] == 2000


def test_target_update(test_connection):
    """Проверяет обновление цели за один день без создания дубликата."""

    create_energy_user(test_connection)
    tdee = recalculate_tdee(test_connection, 1, "2026-12-01")

    set_calorie_target(test_connection, 1, "2026-12-01", 2000)
    set_calorie_target(test_connection, 1, "2026-12-01", 2100)

    settings = get_energy_settings(test_connection, 1, "2026-12-01")
    count = test_connection.execute(
        "SELECT COUNT(*) FROM energy_settings WHERE user_id = 1"
    ).fetchone()[0]

    assert count == 1
    assert settings["calorie_target"] == 2100
    assert settings["tdee"] == pytest.approx(tdee)


def test_incomplete_profile(test_connection):
    """Проверяет отсутствие расхода при незаполненном профиле."""

    test_connection.execute(
        "INSERT INTO users (id, login, password_hash) VALUES (1, 'test', 'dummy')"
    )

    assert recalculate_tdee(test_connection, 1, "2026-12-01") is None
    assert get_energy_settings(test_connection, 1, "2026-12-01") is None

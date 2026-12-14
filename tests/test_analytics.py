"""Модульные и интеграционные тесты бизнес-логики раздела аналитики."""

import math

import pytest

from analytics.energy import (
    get_daily_energy_balance,
    get_period_energy_stats,
    update_calorie_target,
)
from analytics.weight import (
    DuplicateWeightRecordError,
    add_weight_record,
    delete_weight_record,
    get_current_weight,
    get_target_weight,
    get_weight_progress,
    get_weight_records,
    update_target_weight,
    update_weight_record,
)
from common.energy import (
    get_energy_settings,
    recalculate_tdee,
    set_calorie_target,
)


def _create_user(
    connection,
    login="user1",
    sex="male",
    age=30,
    height_cm=180.0,
    activity_level="moderate",
    target_weight=None,
):
    """Создаёт тестового пользователя и возвращает его id."""

    with connection:
        cursor = connection.execute(
            """
            INSERT INTO users (
                login, password_hash, sex, age, height_cm,
                activity_level, target_weight
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                login,
                "test_hash",
                sex,
                age,
                height_cm,
                activity_level,
                target_weight,
            ),
        )
    return int(cursor.lastrowid)


def _add_food_day(connection, user_id, diary_date, calories, is_completed):
    """Создаёт день дневника и запись питания с заданной калорийностью."""

    with connection:
        day_cursor = connection.execute(
            """
            INSERT INTO diary_days (user_id, diary_date, is_completed)
            VALUES (?, ?, ?)
            """,
            (user_id, diary_date, int(is_completed)),
        )
        day_id = int(day_cursor.lastrowid)
        connection.execute(
            """
            INSERT INTO food_records (
                day_id, product_id, product_name,
                calories_per_100g, weight_g, meal_type
            )
            VALUES (?, NULL, ?, ?, 100.0, 'lunch')
            """,
            (day_id, "Тестовое блюдо", calories),
        )


def test_daily_balance_completed_and_preliminary(test_connection):
    user_id = _create_user(test_connection)
    with test_connection:
        test_connection.execute(
            """
            INSERT INTO energy_settings
                (user_id, effective_date, tdee, calorie_target)
            VALUES (?, ?, ?, ?)
            """,
            (user_id, "2026-12-01", 2400.0, 2000.0),
        )

    _add_food_day(test_connection, user_id, "2026-12-01", 1800.0, True)
    _add_food_day(test_connection, user_id, "2026-12-02", 1000.0, False)

    completed = get_daily_energy_balance(test_connection, user_id, "2026-12-01")
    assert completed.consumed_calories == pytest.approx(1800.0)
    assert completed.tdee == pytest.approx(2400.0)
    assert completed.calorie_target == pytest.approx(2000.0)
    assert completed.balance == pytest.approx(-600.0)
    assert completed.remaining_to_target == pytest.approx(200.0)
    assert completed.is_completed is True
    assert completed.is_preliminary is False

    preliminary = get_daily_energy_balance(
        test_connection, user_id, "2026-12-02"
    )
    assert preliminary.consumed_calories == pytest.approx(1000.0)
    assert preliminary.balance == pytest.approx(-1400.0)
    assert preliminary.is_completed is False
    assert preliminary.is_preliminary is True


def test_daily_balance_without_records_is_not_zero(test_connection):
    user_id = _create_user(test_connection)
    with test_connection:
        test_connection.execute(
            """
            INSERT INTO energy_settings
                (user_id, effective_date, tdee, calorie_target)
            VALUES (?, ?, ?, ?)
            """,
            (user_id, "2026-12-01", 2400.0, 2100.0),
        )
        # Пустой день в diary_days без записей в food_records.
        test_connection.execute(
            """
            INSERT INTO diary_days (user_id, diary_date, is_completed)
            VALUES (?, ?, 0)
            """,
            (user_id, "2026-12-05"),
        )

    daily = get_daily_energy_balance(test_connection, user_id, "2026-12-05")
    assert daily.has_records is False
    assert daily.consumed_calories is None
    assert daily.balance is None
    assert daily.remaining_to_target is None
    assert daily.tdee == pytest.approx(2400.0)
    assert daily.calorie_target == pytest.approx(2100.0)


def test_period_stats_rules_completed_missing_tdee_and_preliminary(
    test_connection,
):
    user_id = _create_user(test_connection)
    # День 01: завершён, но TDEE ещё не задан.
    _add_food_day(test_connection, user_id, "2026-12-01", 1800.0, True)
    # День 02: завершён, TDEE = 2400 -> баланс = -400.
    with test_connection:
        test_connection.execute(
            """
            INSERT INTO energy_settings
                (user_id, effective_date, tdee, calorie_target)
            VALUES (?, ?, ?, ?)
            """,
            (user_id, "2026-12-02", 2400.0, 2100.0),
        )
    _add_food_day(test_connection, user_id, "2026-12-02", 2000.0, True)
    # День 03: не завершён -> предварительный баланс, в итоги не входит.
    _add_food_day(test_connection, user_id, "2026-12-03", 1000.0, False)
    # День 04: без записей — не учитывается как 0.
    # День 05: вне периода — не должен попасть.
    _add_food_day(test_connection, user_id, "2026-12-05", 3000.0, True)

    stats = get_period_energy_stats(
        test_connection, user_id, "2026-12-01", "2026-12-04"
    )
    assert len(stats.days) == 3
    assert stats.completed_days_count == 2
    assert stats.balance_days_count == 1
    assert stats.average_calories == pytest.approx(1900.0)
    assert stats.total_balance == pytest.approx(-400.0)
    assert stats.days[0].balance is None
    assert stats.days[1].balance == pytest.approx(-400.0)
    assert stats.days[2].balance == pytest.approx(-1400.0)
    assert stats.days[2].is_preliminary is True


def test_period_stats_empty_and_invalid_range(test_connection):
    user_id = _create_user(test_connection)

    stats = get_period_energy_stats(
        test_connection, user_id, "2026-12-01", "2026-12-07"
    )
    assert stats.days == ()
    assert stats.average_calories is None
    assert stats.total_balance is None

    with pytest.raises(ValueError):
        get_period_energy_stats(
            test_connection, user_id, "2026-12-10", "2026-12-01"
        )


def test_period_stats_preserves_historical_tdee_and_isolates_users(
    test_connection,
):
    user1 = _create_user(test_connection, login="u1")
    user2 = _create_user(test_connection, login="u2")

    with test_connection:
        test_connection.execute(
            """
            INSERT INTO energy_settings
                (user_id, effective_date, tdee, calorie_target)
            VALUES (?, '2026-12-01', 2500.0, 2200.0),
                   (?, '2026-12-05', 2300.0, 2000.0),
                   (?, '2026-12-01', 3000.0, 2800.0)
            """,
            (user1, user1, user2),
        )

    _add_food_day(test_connection, user1, "2026-12-02", 2000.0, True)
    _add_food_day(test_connection, user1, "2026-12-06", 2000.0, True)
    _add_food_day(test_connection, user2, "2026-12-02", 2900.0, True)

    stats = get_period_energy_stats(
        test_connection, user1, "2026-12-02", "2026-12-06"
    )
    assert [day.tdee for day in stats.days] == [
        pytest.approx(2500.0),
        pytest.approx(2300.0),
    ]
    assert stats.total_balance == pytest.approx(-800.0)


def test_update_calorie_target_preserves_tdee_and_validates(test_connection):
    user_id = _create_user(test_connection)
    with test_connection:
        test_connection.execute(
            """
            INSERT INTO energy_settings
                (user_id, effective_date, tdee, calorie_target)
            VALUES (?, '2026-12-01', 2500.0, 2100.0)
            """,
            (user_id,),
        )

    updated = update_calorie_target(
        test_connection, user_id, 1950.0, effective_date="2026-12-10"
    )
    assert updated == pytest.approx(1950.0)

    old_settings = get_energy_settings(test_connection, user_id, "2026-12-05")
    new_settings = get_energy_settings(test_connection, user_id, "2026-12-10")
    assert old_settings["calorie_target"] == pytest.approx(2100.0)
    assert new_settings["calorie_target"] == pytest.approx(1950.0)
    assert new_settings["tdee"] == pytest.approx(2500.0)

    for bad_value in (0, -500, math.nan, math.inf, True):
        with pytest.raises(ValueError):
            update_calorie_target(
                test_connection, user_id, bad_value, effective_date="2026-12-10"
            )


def test_add_weight_recalculates_tdee_only_from_today(test_connection):
    user_id = _create_user(
        test_connection,
        sex="male",
        age=30,
        height_cm=180.0,
        activity_level="moderate",
    )

    # 80 кг -> BMR = 1780, TDEE = 1780 * 1.55 = 2759.0
    add_weight_record(
        test_connection,
        user_id,
        "2026-12-01",
        80.0,
        today="2026-12-01",
    )
    with test_connection:
        set_calorie_target(test_connection, user_id, "2026-12-01", 2200.0)

    # 75 кг -> BMR = 1730, TDEE = 1730 * 1.55 = 2681.5 (действует с 10.12).
    add_weight_record(
        test_connection,
        user_id,
        "2026-12-09",
        75.0,
        today="2026-12-10",
    )

    past = get_energy_settings(test_connection, user_id, "2026-12-05")
    current = get_energy_settings(test_connection, user_id, "2026-12-10")
    assert past["tdee"] == pytest.approx(2759.0)
    assert current["tdee"] == pytest.approx(2681.5)
    assert current["calorie_target"] == pytest.approx(2200.0)


def test_weight_duplicate_replace_and_validation(test_connection):
    user_id = _create_user(test_connection)
    first = add_weight_record(
        test_connection, user_id, "2026-12-05", 82.5, today="2026-12-10"
    )

    with pytest.raises(DuplicateWeightRecordError) as exc_info:
        add_weight_record(
            test_connection, user_id, "2026-12-05", 81.9, today="2026-12-10"
        )
    assert exc_info.value.existing_weight_kg == pytest.approx(82.5)

    replaced = add_weight_record(
        test_connection,
        user_id,
        "2026-12-05",
        81.9,
        replace_existing=True,
        today="2026-12-10",
    )
    assert replaced.id == first.id
    assert replaced.weight_kg == pytest.approx(81.9)
    assert len(get_weight_records(test_connection, user_id)) == 1

    with pytest.raises(ValueError):
        add_weight_record(
            test_connection, user_id, "2026-12-11", 81.0, today="2026-12-10"
        )
    for bad_weight in (0, -70, math.nan, math.inf, False):
        with pytest.raises(ValueError):
            add_weight_record(
                test_connection,
                user_id,
                "2026-12-06",
                bad_weight,
                today="2026-12-10",
            )


def test_weight_update_delete_current_by_date_and_isolation(test_connection):
    user1 = _create_user(test_connection, login="u1")
    user2 = _create_user(test_connection, login="u2")

    # Вставляем более раннюю дату ПОСЛЕ поздней — текущим должен быть 10.12.
    newer = add_weight_record(
        test_connection, user1, "2026-12-10", 78.0, today="2026-12-10"
    )
    older = add_weight_record(
        test_connection, user1, "2026-12-02", 80.0, today="2026-12-10"
    )
    assert get_current_weight(test_connection, user1).record_date == "2026-12-10"

    # Чужой пользователь не может изменять и удалять записи user1.
    with pytest.raises(ValueError):
        update_weight_record(
            test_connection,
            user2,
            older.id,
            "2026-12-03",
            79.0,
            today="2026-12-10",
        )
    with pytest.raises(ValueError):
        delete_weight_record(
            test_connection, user2, newer.id, today="2026-12-10"
        )

    # Конфликт дат при редактировании и замена при replace_existing=True.
    with pytest.raises(DuplicateWeightRecordError):
        update_weight_record(
            test_connection,
            user1,
            older.id,
            "2026-12-10",
            77.5,
            today="2026-12-10",
        )

    updated = update_weight_record(
        test_connection,
        user1,
        older.id,
        "2026-12-10",
        77.5,
        replace_existing=True,
        today="2026-12-10",
    )
    assert updated.weight_kg == pytest.approx(77.5)
    assert len(get_weight_records(test_connection, user1)) == 1

    # Удаление последнего взвешивания сбрасывает текущий TDEE на None.
    delete_weight_record(test_connection, user1, updated.id, today="2026-12-10")
    assert get_current_weight(test_connection, user1) is None
    settings = get_energy_settings(test_connection, user1, "2026-12-10")
    assert settings["tdee"] is None


def test_target_weight_and_progress_analysis(test_connection):
    user_id = _create_user(test_connection)

    # Пустой период и отсутствие целевого веса.
    empty = get_weight_progress(
        test_connection, user_id, "2026-12-01", "2026-12-10"
    )
    assert empty.current_weight is None
    assert empty.target_weight is None
    assert empty.period_change is None
    assert empty.difference_to_target is None

    # Одно взвешивание: изменение за период ещё не рассчитывается.
    add_weight_record(
        test_connection, user_id, "2026-12-01", 86.2, today="2026-12-10"
    )
    update_target_weight(test_connection, user_id, 80.0)
    assert get_target_weight(test_connection, user_id) == pytest.approx(80.0)

    one_record = get_weight_progress(
        test_connection, user_id, "2026-12-01", "2026-12-10"
    )
    assert one_record.current_weight == pytest.approx(86.2)
    assert one_record.period_change is None
    assert one_record.difference_to_target == pytest.approx(6.2)

    # Несколько взвешиваний + проверка включительных границ периода.
    add_weight_record(
        test_connection, user_id, "2026-12-05", 85.8, today="2026-12-10"
    )
    add_weight_record(
        test_connection, user_id, "2026-12-10", 85.4, today="2026-12-10"
    )
    full = get_weight_progress(
        test_connection, user_id, "2026-12-01", "2026-12-10"
    )
    assert len(full.records) == 3
    assert full.period_change == pytest.approx(-0.8)
    assert full.difference_to_target == pytest.approx(5.4)

    # Сброс целевой массы тела.
    update_target_weight(test_connection, user_id, None)
    without_target = get_weight_progress(
        test_connection, user_id, "2026-12-01", "2026-12-10"
    )
    assert without_target.target_weight is None
    assert without_target.difference_to_target is None

    # Пересчёт BMR/TDEE для убедительности после всех операций.
    with test_connection:
        tdee = recalculate_tdee(test_connection, user_id, "2026-12-10")
    assert tdee is not None
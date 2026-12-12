from common.constants import ACTIVITY_FACTORS


def calculate_bmr(sex, age, height_cm, weight_kg):
    """Рассчитывает основной обмен по формуле Миффлина — Сан Жеора."""

    if sex not in ("male", "female"):
        raise ValueError("Неизвестное обозначение пола")

    if age <= 0 or height_cm <= 0 or weight_kg <= 0:
        raise ValueError("Характеристики должны быть положительными")

    correction = 5 if sex == "male" else -161
    return 10 * weight_kg + 6.25 * height_cm - 5 * age + correction


def get_energy_settings(connection, user_id, selected_date):
    """Возвращает параметры, действовавшие на указанную дату, или None."""

    return connection.execute(
        """
        SELECT effective_date, tdee, calorie_target
        FROM energy_settings
        WHERE user_id = ? AND effective_date <= ?
        ORDER BY effective_date DESC
        LIMIT 1
        """,
        (user_id, selected_date)
    ).fetchone()


def _save_settings(connection, user_id, effective_date, tdee, target):
    """Создаёт запись истории или обновляет запись за ту же дату."""

    connection.execute(
        """
        INSERT INTO energy_settings
            (user_id, effective_date, tdee, calorie_target)
        VALUES (?, ?, ?, ?)
        ON CONFLICT (user_id, effective_date) DO UPDATE SET
            tdee = excluded.tdee,
            calorie_target = excluded.calorie_target
        """,
        (user_id, effective_date, tdee, target)
    )


def recalculate_tdee(connection, user_id, effective_date):
    """Пересчитывает расход, сохраняя установленную пользователем цель."""

    user = connection.execute(
        "SELECT * FROM users WHERE id = ?",
        (user_id,)
    ).fetchone()

    if user is None:
        raise ValueError("Пользователь не найден")

    # Берём последнее взвешивание не позднее даты расчёта.
    weight = connection.execute(
        """
        SELECT weight_kg
        FROM weight_records
        WHERE user_id = ? AND record_date <= ?
        ORDER BY record_date DESC
        LIMIT 1
        """,
        (user_id, effective_date)
    ).fetchone()

    tdee = None

    # Не рассчитываем расход при неполном профиле или отсутствии веса.
    if (
        user["sex"] in ("male", "female")
        and user["age"] is not None
        and user["height_cm"] is not None
        and user["activity_level"] in ACTIVITY_FACTORS
        and weight is not None
    ):
        bmr = calculate_bmr(
            user["sex"], user["age"], user["height_cm"], weight["weight_kg"]
        )
        if bmr > 0:
            tdee = bmr * ACTIVITY_FACTORS[user["activity_level"]]

    previous = get_energy_settings(connection, user_id, effective_date)
    target = previous["calorie_target"] if previous is not None else None

    # Не создаём пустую историю, если параметров ещё никогда не было.
    if tdee is not None or previous is not None:
        _save_settings(connection, user_id, effective_date, tdee, target)

    return tdee


def set_calorie_target(connection, user_id, effective_date, target):
    """Сохраняет новую цель питания, не изменяя расчётный расход."""

    if not target > 0:
        raise ValueError("Цель питания должна быть положительной")

    previous = get_energy_settings(connection, user_id, effective_date)
    tdee = previous["tdee"] if previous is not None else None

    _save_settings(connection, user_id, effective_date, tdee, target)

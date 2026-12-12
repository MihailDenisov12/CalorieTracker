from pathlib import Path
from datetime import date, timedelta
from contextlib import closing

from common.context import AppContext
from database.connection import (
    get_connection,
    initialize_database,
    seed_database
)


def create_demo_context(db_path: Path):
    """Создаёт демонстрационные данные в новой базе для разработки."""

    initialize_database(db_path)
    seed_database(db_path)

    today = date.today()

    with closing(get_connection(db_path)) as connection:

        # Создаём демонстрационного пользователя
        cursor = connection.execute(
            """
            INSERT INTO users
                (login, password_hash, sex, age,
                 height_cm, activity_level, target_weight)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            ("test", "dummy_hash", "male", 30,
             170, "light", 70)
        )

        user_id = cursor.lastrowid

        # Заполняем историю взвешиваний
        connection.executemany(
            """
            INSERT INTO weight_records
                (user_id, record_date, weight_kg)
            VALUES (?, ?, ?)
            """,
            [
                (user_id, (today - timedelta(days=6)).isoformat(), 72),
                (user_id, (today - timedelta(days=3)).isoformat(), 71.5),
                (user_id, today.isoformat(), 71)
            ]
        )

        # Добавляем историю энергетических параметров
        connection.executemany(
            """
            INSERT INTO energy_settings
                (user_id, effective_date, tdee, calorie_target)
            VALUES (?, ?, ?, ?)
            """,
            [
                (user_id, (today - timedelta(days=6)).isoformat(),
                 2250, 2100),
                (user_id, (today - timedelta(days=3)).isoformat(),
                 2240, 2100)
            ]
        )

        # Получаем встроенные продукты по их названиям
        rows = connection.execute(
            """
            SELECT id, product_name, calories_per_100g
            FROM products
            WHERE user_id IS NULL
            """
        ).fetchall()

        products = {
            row["product_name"]: row for row in rows
        }

        # Подготавливаем пример дневного рациона
        meals = [
            ("Овсяные хлопья", 80, "breakfast"),
            ("Молоко 2,5%", 250, "breakfast"),
            ("Рис сухой", 100, "lunch"),
            ("Куриная грудка сырая", 250, "lunch"),
            ("Творог 5%", 200, "dinner"),
            ("Яблоко", 180, "snack")
        ]

        # Создаём записи дневника за последние семь дней
        for days_ago in range(6, -1, -1):
            diary_date = today - timedelta(days=days_ago)

            # Текущий день оставляем незавершённым
            is_completed = int(days_ago != 0)

            cursor = connection.execute(
                """
                INSERT INTO diary_days
                    (user_id, diary_date, is_completed)
                VALUES (?, ?, ?)
                """,
                (user_id, diary_date.isoformat(), is_completed)
            )

            day_id = cursor.lastrowid

            # За текущий день добавляем только завтрак
            day_meals = meals[:2] if days_ago == 0 else meals

            for product_name, weight_g, meal_type in day_meals:
                product = products[product_name]

                # Изменяем массу порций для разнообразия статистики
                portion_weight = weight_g + days_ago * 5

                connection.execute(
                    """
                    INSERT INTO food_records
                        (day_id, product_id, product_name,
                         calories_per_100g, weight_g, meal_type)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        day_id,
                        product["id"],
                        product["product_name"],
                        product["calories_per_100g"],
                        portion_weight,
                        meal_type
                    )
                )

        # Сохраняем все демонстрационные записи
        connection.commit()

    return AppContext(
        user_id=user_id,
        login="test",
        db_path=db_path
    )

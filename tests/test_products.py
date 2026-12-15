import pytest

from nutrition.products import (
    get_products,
    add_product,
    update_product,
    delete_product
)


@pytest.fixture
def product_db(test_connection):
    """Создаёт двух пользователей и три продукта в тестовой БД."""

    test_connection.executemany(
        "INSERT INTO users (id, login, password_hash) VALUES (?, ?, ?)",
        [
            (1, "user1", "dummy_hash"),
            (2, "user2", "dummy_hash")
        ]
    )

    test_connection.executemany(
        """
        INSERT INTO products (id, user_id, product_name, calories_per_100g)
        VALUES (?, ?, ?, ?)
        """,
        [
            (1, None, "Яблоко", 52),
            (2, 1, "Домашние котлеты", 165),
            (3, 2, "Домашняя пицца", 240)
        ]
    )

    return test_connection


def test_get_products(product_db):
    """Каждый видит встроенные и только свои личные продукты."""

    assert [row["id"] for row in get_products(product_db, 1)] == [2, 1]
    assert [row["id"] for row in get_products(product_db, 2)] == [3, 1]


def test_search_products(product_db):
    """Поиск учитывает кириллицу, регистр и пробелы по краям."""

    rows = get_products(product_db, 1, "  КОТЛЕТЫ  ")

    assert len(rows) == 1
    assert rows[0]["id"] == 2


def test_search_unavailable_product(product_db):
    """Поиск не открывает доступ к чужому продукту."""

    assert get_products(product_db, 1, "пицца") == []


def test_add_product(product_db):
    """Новый продукт принадлежит пользователю, а название очищается."""

    product_id = add_product(product_db, 1, "  Творог  ", 121.5)

    row = product_db.execute(
        "SELECT * FROM products WHERE id = ?",
        (product_id,)
    ).fetchone()

    assert row["user_id"] == 1
    assert row["product_name"] == "Творог"
    assert row["calories_per_100g"] == 121.5


def test_add_zero_calories(product_db):
    """Нулевая калорийность допустима."""

    product_id = add_product(product_db, 1, "Вода", 0)

    row = product_db.execute(
        "SELECT calories_per_100g FROM products WHERE id = ?",
        (product_id,)
    ).fetchone()

    assert row["calories_per_100g"] == 0


@pytest.mark.parametrize("name, calories", [
    ("", 100),
    ("   ", 100),
    ("Продукт", -1),
    ("Продукт", float("nan")),
    ("Продукт", float("inf"))
])
def test_add_invalid_product(product_db, name, calories):
    """Некорректные данные отклоняются без добавления записей."""

    with pytest.raises(ValueError):
        add_product(product_db, 1, name, calories)

    assert product_db.execute(
        "SELECT COUNT(*) FROM products"
    ).fetchone()[0] == 3


def test_update_product(product_db):
    """Пользователь может редактировать собственный продукт."""

    update_product(product_db, 1, 2, "Котлеты", 180)

    row = product_db.execute(
        "SELECT * FROM products WHERE id = 2"
    ).fetchone()

    assert row["product_name"] == "Котлеты"
    assert row["calories_per_100g"] == 180
    assert row["user_id"] == 1


def test_update_invalid_product(product_db):
    """Недопустимое изменение не портит исходные данные."""

    with pytest.raises(ValueError):
        update_product(product_db, 1, 2, "Котлеты", -1)

    row = product_db.execute(
        "SELECT * FROM products WHERE id = 2"
    ).fetchone()

    assert row["product_name"] == "Домашние котлеты"
    assert row["calories_per_100g"] == 165


@pytest.mark.parametrize("product_id", [1, 3, 999])
def test_update_unavailable_product(product_db, product_id):
    """Нельзя изменить встроенный, чужой или отсутствующий продукт."""

    with pytest.raises(ValueError):
        update_product(product_db, 1, product_id, "Новое название", 100)

    assert [row["product_name"] for row in get_products(product_db, 1)] == [
        "Домашние котлеты", "Яблоко"
    ]

    assert [row["product_name"] for row in get_products(product_db, 2)] == [
        "Домашняя пицца", "Яблоко"
    ]


def test_delete_product(product_db):
    """Собственный продукт удаляется из справочника."""

    delete_product(product_db, 1, 2)

    assert product_db.execute(
        "SELECT * FROM products WHERE id = 2"
    ).fetchone() is None


@pytest.mark.parametrize("product_id", [1, 3, 999])
def test_delete_unavailable_product(product_db, product_id):
    """Нельзя удалить встроенный, чужой или отсутствующий продукт."""

    with pytest.raises(ValueError):
        delete_product(product_db, 1, product_id)

    assert product_db.execute(
        "SELECT COUNT(*) FROM products"
    ).fetchone()[0] == 3


def test_product_history(product_db):
    """Изменение и удаление продукта не изменяет историю питания."""

    product_db.execute(
        "INSERT INTO diary_days (id, user_id, diary_date) VALUES (1, 1, '2026-12-01')"
    )

    product_db.execute(
        """
        INSERT INTO food_records
            (day_id, product_id, product_name,
             calories_per_100g, weight_g, meal_type)
        VALUES (1, 2, 'Домашние котлеты', 165, 250, 'lunch')
        """
    )

    update_product(product_db, 1, 2, "Котлеты", 180)

    row = product_db.execute(
        "SELECT * FROM food_records"
    ).fetchone()

    assert row["product_name"] == "Домашние котлеты"
    assert row["calories_per_100g"] == 165

    delete_product(product_db, 1, 2)

    row = product_db.execute(
        "SELECT * FROM food_records"
    ).fetchone()

    assert row["product_id"] is None
    assert row["product_name"] == "Домашние котлеты"
    assert row["calories_per_100g"] == 165
    assert row["weight_g"] == 250
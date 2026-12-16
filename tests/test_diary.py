from datetime import date, timedelta

import pytest

from nutrition.diary import (
    get_diary_day, get_food_records, add_food_record,
    get_meal_totals, get_daily_total, update_food_record,
    delete_food_record, set_day_completed
)

TEST_DATE = "2026-12-01"


@pytest.fixture
def diary_db(test_connection):
    """Создаёт двух пользователей и три продукта."""
    test_connection.executemany(
        "INSERT INTO users (id, login, password_hash) VALUES (?, ?, ?)",
        [(1, "user1", "dummy_hash"), (2, "user2", "dummy_hash")]
    )
    test_connection.executemany(
        "INSERT INTO products (id, user_id, product_name, calories_per_100g) "
        "VALUES (?, ?, ?, ?)",
        [(1, None, "Яблоко", 52), (2, 1, "Котлеты", 165), (3, 2, "Пицца", 240)]
    )
    return test_connection


def test_empty_diary(diary_db):
    """Просмотр пустого дневника не создаёт день."""
    assert get_food_records(diary_db, 1, TEST_DATE) == []
    assert get_daily_total(diary_db, 1, TEST_DATE) == 0
    assert get_diary_day(diary_db, 1, TEST_DATE) is None


def test_add_food_and_totals(diary_db):
    """Порции сохраняются в одном дне, итоги рассчитываются правильно."""
    record_id = add_food_record(diary_db, 1, TEST_DATE, 2, 250, "lunch")
    add_food_record(diary_db, 1, TEST_DATE, 1, 150, "breakfast")

    day = get_diary_day(diary_db, 1, TEST_DATE)
    records = get_food_records(diary_db, 1, TEST_DATE)
    assert len(records) == 2
    assert day["is_completed"] == 0
    assert all(record["day_id"] == day["id"] for record in records)
    assert records[0]["id"] == record_id
    assert records[0]["product_name"] == "Котлеты"
    assert records[0]["weight_g"] == 250

    totals = get_meal_totals(diary_db, 1, TEST_DATE)
    assert totals == {"breakfast": 78, "lunch": 412.5, "dinner": 0, "snack": 0}
    assert get_daily_total(diary_db, 1, TEST_DATE) == 490.5


def test_diary_isolation(diary_db):
    """Записи пользователей и разных дат не смешиваются."""
    add_food_record(diary_db, 1, TEST_DATE, 2, 250, "lunch")
    add_food_record(diary_db, 2, TEST_DATE, 3, 200, "dinner")
    add_food_record(diary_db, 1, "2026-12-02", 1, 100, "snack")

    first = get_food_records(diary_db, 1, TEST_DATE)
    second = get_food_records(diary_db, 2, TEST_DATE)
    another_day = get_food_records(diary_db, 1, "2026-12-02")
    assert len(first) == len(second) == len(another_day) == 1
    assert first[0]["product_name"] == "Котлеты"
    assert second[0]["product_name"] == "Пицца"
    assert another_day[0]["product_name"] == "Яблоко"


@pytest.mark.parametrize("invalid_date", ["2026-02-30", (date.today() + timedelta(days=1)).isoformat()])
def test_invalid_date(diary_db, invalid_date):
    """Некорректные и будущие даты отклоняются."""
    with pytest.raises(ValueError):
        add_food_record(diary_db, 1, invalid_date, 1, 100, "breakfast")


def test_invalid_meal_type(diary_db):
    with pytest.raises(ValueError):
        add_food_record(diary_db, 1, TEST_DATE, 1, 100, "unknown")
    assert get_diary_day(diary_db, 1, TEST_DATE) is None


def test_unavailable_product(diary_db):
    """Нельзя добавить личный продукт другого пользователя."""
    with pytest.raises(ValueError):
        add_food_record(diary_db, 1, TEST_DATE, 3, 100, "lunch")
    assert get_diary_day(diary_db, 1, TEST_DATE) is None


def test_invalid_weight(diary_db):
    with pytest.raises(ValueError):
        add_food_record(diary_db, 1, TEST_DATE, 1, 0, "breakfast")
    assert get_diary_day(diary_db, 1, TEST_DATE) is None


def test_add_to_completed_day(diary_db):
    add_food_record(diary_db, 1, TEST_DATE, 1, 100, "breakfast")
    set_day_completed(diary_db, 1, TEST_DATE, True)
    add_food_record(diary_db, 1, TEST_DATE, 2, 250, "lunch")
    assert get_diary_day(diary_db, 1, TEST_DATE)["is_completed"] == 0


def test_update_food_record(diary_db):
    record_id = add_food_record(diary_db, 1, TEST_DATE, 2, 250, "lunch")
    set_day_completed(diary_db, 1, TEST_DATE, True)
    update_food_record(diary_db, 1, record_id, 300, "dinner")

    record = get_food_records(diary_db, 1, TEST_DATE)[0]
    assert record["id"] == record_id
    assert record["weight_g"] == 300
    assert record["meal_type"] == "dinner"
    assert get_daily_total(diary_db, 1, TEST_DATE) == 495
    assert get_diary_day(diary_db, 1, TEST_DATE)["is_completed"] == 0


def test_product_history(diary_db):
    """Изменение и удаление продукта не меняют историю питания."""
    record_id = add_food_record(diary_db, 1, TEST_DATE, 2, 250, "lunch")
    diary_db.execute("UPDATE products SET calories_per_100g = 180 WHERE id = 2")
    assert get_daily_total(diary_db, 1, TEST_DATE) == 412.5
    diary_db.execute("DELETE FROM products WHERE id = 2")
    update_food_record(diary_db, 1, record_id, 300, "lunch")

    record = get_food_records(diary_db, 1, TEST_DATE)[0]
    assert record["product_id"] is None
    assert record["product_name"] == "Котлеты"
    assert record["calories_per_100g"] == 165
    assert get_daily_total(diary_db, 1, TEST_DATE) == 495


def test_update_invalid_record(diary_db):
    record_id = add_food_record(diary_db, 1, TEST_DATE, 2, 250, "lunch")
    set_day_completed(diary_db, 1, TEST_DATE, True)
    with pytest.raises(ValueError):
        update_food_record(diary_db, 1, record_id, 0, "lunch")
    assert get_food_records(diary_db, 1, TEST_DATE)[0]["weight_g"] == 250
    assert get_diary_day(diary_db, 1, TEST_DATE)["is_completed"] == 1


def test_foreign_record_access(diary_db):
    """Чужую запись нельзя изменить или удалить."""
    record_id = add_food_record(diary_db, 2, TEST_DATE, 3, 200, "dinner")
    set_day_completed(diary_db, 2, TEST_DATE, True)
    with pytest.raises(ValueError):
        update_food_record(diary_db, 1, record_id, 100, "lunch")
    with pytest.raises(ValueError):
        delete_food_record(diary_db, 1, record_id)
    assert get_daily_total(diary_db, 2, TEST_DATE) == 480
    assert get_diary_day(diary_db, 2, TEST_DATE)["is_completed"] == 1


def test_delete_food_record(diary_db):
    first = add_food_record(diary_db, 1, TEST_DATE, 2, 250, "lunch")
    second = add_food_record(diary_db, 1, TEST_DATE, 1, 100, "snack")
    set_day_completed(diary_db, 1, TEST_DATE, True)
    delete_food_record(diary_db, 1, first)
    assert len(get_food_records(diary_db, 1, TEST_DATE)) == 1
    assert get_daily_total(diary_db, 1, TEST_DATE) == 52
    assert get_diary_day(diary_db, 1, TEST_DATE)["is_completed"] == 0

    delete_food_record(diary_db, 1, second)
    assert get_daily_total(diary_db, 1, TEST_DATE) == 0
    with pytest.raises(ValueError):
        set_day_completed(diary_db, 1, TEST_DATE, True)


def test_complete_and_reopen_day(diary_db):
    add_food_record(diary_db, 1, TEST_DATE, 1, 100, "breakfast")
    add_food_record(diary_db, 2, TEST_DATE, 3, 200, "dinner")
    set_day_completed(diary_db, 1, TEST_DATE, True)
    assert get_diary_day(diary_db, 1, TEST_DATE)["is_completed"] == 1
    assert get_diary_day(diary_db, 2, TEST_DATE)["is_completed"] == 0
    set_day_completed(diary_db, 1, TEST_DATE, False)
    assert get_diary_day(diary_db, 1, TEST_DATE)["is_completed"] == 0
    assert len(get_food_records(diary_db, 1, TEST_DATE)) == 1


def test_set_missing_day_completed(diary_db):
    with pytest.raises(ValueError):
        set_day_completed(diary_db, 1, TEST_DATE, True)
    assert get_diary_day(diary_db, 1, TEST_DATE) is None
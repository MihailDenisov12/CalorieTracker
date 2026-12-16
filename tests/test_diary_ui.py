from contextlib import closing

import pytest
from PySide6.QtCore import QDate
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QMessageBox

from common.constants import MEAL_TYPES
from common.context import AppContext
from common.energy import set_calorie_target
from database.connection import get_connection, initialize_database
from nutrition.diary import add_food_record, set_day_completed, get_food_records, get_diary_day
from nutrition.dialogs import AddFoodDialog, EditFoodDialog, ProductDialog
from nutrition.products import add_product, get_products
from nutrition.ui import create_diary_page


@pytest.fixture
def diary_page(qtbot, tmp_path):
    """Создаёт страницу дневника с независимой тестовой БД."""
    db_path = tmp_path / "diary_ui.db"
    initialize_database(db_path)

    today = QDate.currentDate()
    today_text = today.toString("yyyy-MM-dd")
    yesterday_text = today.addDays(-1).toString("yyyy-MM-dd")

    with closing(get_connection(db_path)) as connection:
        with connection:
            connection.executemany(
                "INSERT INTO users (id, login, password_hash) VALUES (?, ?, ?)",
                [(1, "user1", "dummy_hash"), (2, "user2", "dummy_hash")]
            )
            apple_id = connection.execute(
                "INSERT INTO products (product_name, calories_per_100g) VALUES (?, ?)",
                ("Яблоко", 52)
            ).lastrowid
            cutlets_id = add_product(connection, 1, "Котлеты", 165)
            add_product(connection, 2, "Пицца", 240)

            add_food_record(connection, 1, today_text, apple_id, 150, "breakfast")
            add_food_record(connection, 1, today_text, apple_id, 50, "breakfast")
            add_food_record(connection, 1, today_text, cutlets_id, 200, "lunch")
            add_food_record(connection, 1, today_text, apple_id, 100, "snack")
            add_food_record(connection, 1, yesterday_text, cutlets_id, 100, "dinner")
            set_day_completed(connection, 1, yesterday_text, True)

            # Чужие записи не должны появляться в дневнике пользователя 1.
            add_food_record(connection, 2, today_text, apple_id, 100, "dinner")

    page = create_diary_page(AppContext(1, "user1", db_path))
    qtbot.addWidget(page)
    page.refresh()
    return page


def test_diary_tables_and_totals(diary_page):
    """Записи распределены по приёмам пищи; суммы рассчитаны правильно."""
    tables = diary_page.meal_tables
    assert set(tables) == set(MEAL_TYPES)
    assert diary_page.selected_date() == QDate.currentDate().toString("yyyy-MM-dd")

    assert tables["breakfast"].rowCount() == 2
    assert tables["breakfast"].item(0, 0).text() == "Яблоко"
    assert tables["breakfast"].item(0, 1).text() == "150"
    assert tables["breakfast"].item(0, 2).text() == "78"
    assert tables["lunch"].rowCount() == 1
    assert tables["dinner"].rowCount() == 0
    assert tables["snack"].rowCount() == 1

    assert diary_page.meal_total_labels["breakfast"].text() == "104 ккал"
    assert diary_page.meal_total_labels["lunch"].text() == "330 ккал"
    assert diary_page.meal_total_labels["dinner"].text() == "0 ккал"
    assert diary_page.meal_total_labels["snack"].text() == "52 ккал"
    assert diary_page.total_label.text() == "486 ккал"
    assert diary_page.status_label.text() == "Статус: учёт питания не завершён"


def test_diary_date_navigation(diary_page):
    """При смене даты автоматически обновляются записи и статус."""
    diary_page.previous_button.click()

    assert diary_page.selected_date() == QDate.currentDate().addDays(-1).toString("yyyy-MM-dd")
    assert diary_page.meal_tables["breakfast"].rowCount() == 0
    assert diary_page.meal_tables["dinner"].item(0, 0).text() == "Котлеты"
    assert diary_page.total_label.text() == "165 ккал"
    assert diary_page.status_label.text() == "Статус: учёт питания завершён"
    assert diary_page.next_button.isEnabled()

    diary_page.next_button.click()
    assert diary_page.total_label.text() == "486 ккал"
    assert not diary_page.next_button.isEnabled()
    diary_page.date_edit.setDate(QDate.currentDate().addDays(1))
    assert diary_page.date_edit.date() == QDate.currentDate()


def test_add_food_dialog_search_and_calories(diary_page, qtbot):
    """Поиск, доступность продукта и автоматический расчёт порции."""
    with closing(get_connection(diary_page.context.db_path)) as connection:
        products = get_products(connection, diary_page.context.user_id)
    dialog = AddFoodDialog(products, diary_page.selected_date(), "breakfast", diary_page.context)
    qtbot.addWidget(dialog)

    assert dialog.product_list.count() == 2
    assert not dialog.save_button.isEnabled()
    dialog.search_input.setText("ЯБЛ")
    assert dialog.product_list.count() == 1
    dialog.product_list.setCurrentRow(0)
    assert dialog.calories_label.text() == "52 ккал"
    dialog.weight_input.setValue(250)
    assert dialog.calories_label.text() == "130 ккал"
    assert dialog.save_button.isEnabled()

    dialog.search_input.setText("Пицца")
    assert dialog.product_list.count() == 0
    assert dialog.calories_label.text() == "—"
    assert not dialog.save_button.isEnabled()
    dialog.accept()
    assert dialog.result() != QDialog.DialogCode.Accepted


@pytest.mark.parametrize("meal_type", ["breakfast", "dinner"])
def test_add_food_from_ui(diary_page, monkeypatch, meal_type):
    """Кнопки добавляют порции в соответствующие приёмы пищи."""
    table = diary_page.meal_tables[meal_type]
    initial_count = table.rowCount()

    def confirm(dialog):
        dialog.search_input.setText("Яблоко")
        dialog.product_list.setCurrentRow(0)
        dialog.weight_input.setValue(250)
        dialog.save_button.click()
        return dialog.result()

    monkeypatch.setattr(AddFoodDialog, "exec", confirm)
    diary_page.meal_add_buttons[meal_type].click()

    assert table.rowCount() == initial_count + 1
    assert table.item(initial_count, 0).text() == "Яблоко"
    assert table.item(initial_count, 1).text() == "250"
    assert table.item(initial_count, 2).text() == "130"
    assert diary_page.total_label.text() == "616 ккал"

    with closing(get_connection(diary_page.context.db_path)) as connection:
        records = get_food_records(connection, 1, diary_page.selected_date())
    assert len(records) == 5
    assert records[-1]["meal_type"] == meal_type
    assert records[-1]["weight_g"] == 250


def test_edit_food_from_ui(diary_page, monkeypatch):
    """Изменение массы и перенос записи в другой приём пищи."""
    diary_page.meal_tables["breakfast"].selectRow(1)
    record_id = diary_page.selected_record("breakfast")["id"]

    def confirm(dialog):
        assert dialog.weight_input.value() == 50
        assert dialog.meal_input.currentData() == "breakfast"
        assert dialog.calories_label.text() == "26 ккал"
        dialog.weight_input.setValue(200)
        dialog.meal_input.setCurrentIndex(dialog.meal_input.findData("dinner"))
        assert dialog.calories_label.text() == "104 ккал"
        dialog.buttons.button(QDialogButtonBox.StandardButton.Save).click()
        return dialog.result()

    monkeypatch.setattr(EditFoodDialog, "exec", confirm)
    diary_page.meal_edit_buttons["breakfast"].click()

    assert diary_page.meal_tables["breakfast"].rowCount() == 1
    assert diary_page.meal_tables["breakfast"].item(0, 1).text() == "150"
    assert diary_page.meal_tables["dinner"].item(0, 1).text() == "200"
    assert diary_page.total_label.text() == "564 ккал"

    with closing(get_connection(diary_page.context.db_path)) as connection:
        records = get_food_records(connection, 1, diary_page.selected_date())
    record = next(record for record in records if record["id"] == record_id)
    assert len(records) == 4
    assert record["meal_type"] == "dinner"
    assert record["weight_g"] == 200


@pytest.mark.parametrize("answer, expected_total", [
    (QMessageBox.StandardButton.Yes, "460 ккал"),
    (QMessageBox.StandardButton.No, "486 ккал")
])
def test_delete_food_from_ui(diary_page, monkeypatch, answer, expected_total):
    """Подтверждение или отмена удаления конкретной порции."""
    diary_page.meal_tables["breakfast"].selectRow(1)
    record_id = diary_page.selected_record("breakfast")["id"]

    def confirm(message):
        return answer.value

    monkeypatch.setattr(QMessageBox, "exec", confirm)
    diary_page.meal_delete_buttons["breakfast"].click()
    diary_page.refresh()
    assert diary_page.total_label.text() == expected_total

    with closing(get_connection(diary_page.context.db_path)) as connection:
        records = get_food_records(connection, 1, diary_page.selected_date())
    ids = [record["id"] for record in records]
    assert (record_id in ids) == (answer == QMessageBox.StandardButton.No)
    assert len(records) == (3 if answer == QMessageBox.StandardButton.Yes else 4)


def test_complete_and_reopen_from_ui(diary_page):
    """Кнопка сохраняет завершённость и позволяет её отменить."""
    assert diary_page.complete_button.isEnabled()
    assert not diary_page.day_completed

    diary_page.complete_button.click()
    assert diary_page.day_completed
    assert diary_page.complete_button.text() == "Отменить завершение"

    with closing(get_connection(diary_page.context.db_path)) as connection:
        day = get_diary_day(connection, 1, diary_page.selected_date())
        assert day["is_completed"] == 1

    diary_page.complete_button.click()
    assert not diary_page.day_completed
    assert diary_page.complete_button.text() == "Завершить день"

    with closing(get_connection(diary_page.context.db_path)) as connection:
        day = get_diary_day(connection, 1, diary_page.selected_date())
        assert day["is_completed"] == 0


def test_empty_day_cannot_be_completed(diary_page):
    """Пустой день нельзя завершить."""
    diary_page.date_edit.setDate(QDate.currentDate().addDays(-2))
    assert not diary_page.complete_button.isEnabled()
    diary_page.complete_button.click()

    with closing(get_connection(diary_page.context.db_path)) as connection:
        assert get_diary_day(connection, 1, diary_page.selected_date()) is None


def test_daily_goal_history(diary_page):
    """Цель берётся за выбранную дату, остаток и превышение пересчитываются."""
    today = diary_page.selected_date()
    yesterday = QDate.currentDate().addDays(-1).toString("yyyy-MM-dd")

    with closing(get_connection(diary_page.context.db_path)) as connection:
        with connection:
            set_calorie_target(connection, 1, yesterday, 200)
            set_calorie_target(connection, 1, today, 400)

    diary_page.refresh()
    assert diary_page.target_label.text() == "400 ккал"
    assert diary_page.remaining_title.text() == "Превышение цели"
    assert diary_page.remaining_label.text() == "86 ккал"
    assert diary_page.goal_progress.value() == 100

    diary_page.previous_button.click()
    assert diary_page.target_label.text() == "200 ккал"
    assert diary_page.remaining_title.text() == "Осталось до цели"
    assert diary_page.remaining_label.text() == "35 ккал"
    assert diary_page.goal_progress.value() == 82


def test_missing_daily_goal(diary_page):
    """Отсутствие цели не мешает отображать фактические записи."""
    assert diary_page.total_label.text() == "486 ккал"
    assert diary_page.target_label.text() == "Не задана"
    assert diary_page.remaining_label.text() == "—"
    assert diary_page.goal_progress.value() == 0
    assert diary_page.goal_progress.format() == "Цель не задана"


def test_create_product_from_food_dialog(diary_page, monkeypatch):
    """Новый личный продукт сразу доступен для добавления порции."""
    def confirm_product(dialog):
        assert dialog.name_input.text() == "Творог"
        dialog.name_input.setText("Творог домашний")
        dialog.calories_input.setValue(120)
        dialog.buttons.button(QDialogButtonBox.StandardButton.Save).click()
        return dialog.result()

    def confirm_food(dialog):
        dialog.search_input.setText("Творог")
        dialog.weight_input.setValue(200)
        dialog.create_product_button.click()
        assert dialog.selected_product()["product_name"] == "Творог домашний"
        assert dialog.calories_label.text() == "240 ккал"
        dialog.save_button.click()
        return dialog.result()

    monkeypatch.setattr(ProductDialog, "exec", confirm_product)
    monkeypatch.setattr(AddFoodDialog, "exec", confirm_food)
    diary_page.meal_add_buttons["breakfast"].click()

    assert diary_page.total_label.text() == "726 ккал"
    with closing(get_connection(diary_page.context.db_path)) as connection:
        products = get_products(connection, 1, "Творог домашний")
        records = get_food_records(connection, 1, diary_page.selected_date())
        assert len(products) == 1
        assert products[0]["user_id"] == 1
        assert records[-1]["product_id"] == products[0]["id"]
        assert records[-1]["weight_g"] == 200
        assert get_products(connection, 2, "Творог домашний") == []
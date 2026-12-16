from contextlib import closing

import pytest
from PySide6.QtWidgets import QDialogButtonBox, QMessageBox

from common.context import AppContext
from database.connection import get_connection, initialize_database
from nutrition.products import add_product
from nutrition.ui import create_products_page
from nutrition.dialogs import ProductDialog


@pytest.fixture
def products_page(qtbot, tmp_path):
    """Создаёт страницу с независимой тестовой базой данных."""

    db_path = tmp_path / "products_ui.db"
    initialize_database(db_path)

    with closing(get_connection(db_path)) as connection:
        with connection:
            connection.executemany(
                "INSERT INTO users (id, login, password_hash) VALUES (?, ?, ?)",
                [(1, "user1", "dummy_hash"), (2, "user2", "dummy_hash")]
            )
            connection.execute(
                "INSERT INTO products (product_name, calories_per_100g) VALUES (?, ?)",
                ("Яблоко", 52)
            )
            add_product(connection, 1, "Котлеты", 165)
            add_product(connection, 2, "Пицца", 240)

    page = create_products_page(AppContext(1, "user1", db_path))
    qtbot.addWidget(page)
    page.refresh()
    return page


def test_products_table(products_page):
    """Таблица показывает только доступные продукты."""
    table = products_page.table
    assert table.rowCount() == 2
    assert table.item(0, 0).text() == "Котлеты"
    assert table.item(0, 1).text() == "165"
    assert table.item(0, 2).text() == "Мой продукт"
    assert table.item(1, 0).text() == "Яблоко"
    assert table.item(1, 2).text() == "Встроенный"


def test_products_search(products_page):
    """Изменение текста запускает поиск без дополнительной кнопки."""
    products_page.search_input.setText("ЯБЛ")
    assert products_page.table.rowCount() == 1
    assert products_page.table.item(0, 0).text() == "Яблоко"

    products_page.search_input.setText("Пицца")
    assert products_page.table.rowCount() == 0

    products_page.search_input.clear()
    assert products_page.table.rowCount() == 2


def test_product_action_buttons(products_page):
    """Редактирование и удаление доступны только для личных продуктов."""

    assert products_page.add_button.isEnabled()
    assert not products_page.edit_button.isEnabled()
    assert not products_page.delete_button.isEnabled()

    products_page.table.selectRow(0)

    assert products_page.edit_button.isEnabled()
    assert products_page.delete_button.isEnabled()

    products_page.table.selectRow(1)

    assert not products_page.edit_button.isEnabled()
    assert not products_page.delete_button.isEnabled()


def test_add_product_from_ui(products_page, monkeypatch):
    """Кнопка добавления сохраняет продукт и обновляет таблицу."""

    def confirm(dialog):
        dialog.name_input.setText("Творог")
        dialog.calories_input.setValue(121.5)
        dialog.buttons.button(QDialogButtonBox.StandardButton.Save).click()
        return dialog.result()

    monkeypatch.setattr(ProductDialog, "exec", confirm)

    products_page.add_button.click()

    assert products_page.table.rowCount() == 3
    assert products_page.table.item(1, 0).text() == "Творог"
    assert products_page.table.item(1, 1).text() == "121.5"


@pytest.mark.parametrize("answer, expected_count", [
    (QMessageBox.StandardButton.Yes, 1),
    (QMessageBox.StandardButton.No, 2)
])
def test_delete_product_from_ui(products_page, monkeypatch, answer, expected_count):
    """Удаление зависит от ответа пользователя в окне подтверждения."""

    def confirm(message):
        return answer.value

    monkeypatch.setattr(QMessageBox, "exec", confirm)

    products_page.table.selectRow(0)
    products_page.delete_button.click()

    products_page.refresh()

    assert products_page.table.rowCount() == expected_count

    if expected_count == 1:
        assert products_page.table.item(0, 0).text() == "Яблоко"


def test_edit_product_from_ui(products_page, monkeypatch):
    """Диалог загружает исходные данные и сохраняет изменения."""

    def confirm(dialog):
        assert dialog.name_input.text() == "Котлеты"
        assert dialog.calories_input.value() == 165

        dialog.name_input.setText("Домашние котлеты")
        dialog.calories_input.setValue(180)
        dialog.buttons.button(QDialogButtonBox.StandardButton.Save).click()

        return dialog.result()

    monkeypatch.setattr(ProductDialog, "exec", confirm)
    products_page.table.selectRow(0)
    products_page.edit_button.click()

    assert products_page.table.rowCount() == 2
    assert products_page.table.item(0, 0).text() == "Домашние котлеты"
    assert products_page.table.item(0, 1).text() == "180"
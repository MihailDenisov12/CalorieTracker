from contextlib import closing
from sqlite3 import Error, Row

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QLabel, QLineEdit, QTableWidget, QTableWidgetItem,
    QHeaderView, QAbstractItemView, QVBoxLayout,
    QHBoxLayout, QPushButton, QDialog, QMessageBox
)

from common.context import AppContext
from common.pages import BasePage
from database.connection import get_connection
from nutrition.products import get_products, add_product, update_product, delete_product
from nutrition.dialogs import ProductDialog


class ProductsPage(BasePage):
    """Страница просмотра, поиска и управления продуктами."""

    def __init__(self, context: AppContext):
        super().__init__(context)
        self.products: list[Row] = []

        layout = QVBoxLayout(self)

        heading = QLabel("Справочник продуктов")
        heading.setObjectName("pageTitle")
        description = QLabel("Поиск и управление продуктами")

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Введите название продукта")

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([
            "Название продукта", "ккал / 100 г", "Источник"
        ])
        self.table.verticalHeader().hide()
        self.table.setAlternatingRowColors(True)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)

        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)

        self.count_label = QLabel("Найдено продуктов: 0")
        self.count_label.setTextFormat(Qt.TextFormat.PlainText)
        self.selection_label = QLabel("Выберите продукт в таблице")
        self.selection_label.setTextFormat(Qt.TextFormat.PlainText)
        self.selection_label.setWordWrap(True)

        self.add_button = QPushButton("Добавить")
        self.edit_button = QPushButton("Редактировать")
        self.delete_button = QPushButton("Удалить")

        actions = QHBoxLayout()
        actions.addWidget(self.add_button)
        actions.addWidget(self.edit_button)
        actions.addWidget(self.delete_button)
        actions.addStretch()

        layout.addWidget(heading)
        layout.addWidget(description)
        layout.addWidget(QLabel("Поиск по названию"))
        layout.addWidget(self.search_input)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.count_label)
        layout.addWidget(self.selection_label)
        layout.addLayout(actions)

        self.search_input.textChanged.connect(self.refresh)
        self.table.itemSelectionChanged.connect(self.update_selection)

        self.add_button.clicked.connect(self.add_new_product)
        self.edit_button.clicked.connect(self.edit_selected_product)
        self.delete_button.clicked.connect(self.delete_selected_product)

        self.update_selection()

    def refresh(self):
        """Загружает доступные продукты с учётом текущего поиска."""

        try:
            with closing(get_connection(self.context.db_path)) as connection:
                products = get_products(
                    connection, self.context.user_id, self.search_input.text()
                )
        except Error as error:
            self.fill_table([])
            self.count_label.setText(f"Ошибка загрузки продуктов: {error}")
            return

        self.fill_table(products)

    def fill_table(self, products: list[Row]):
        """Заменяет содержимое таблицы результатами поиска."""

        self.table.clearSelection()
        self.table.setRowCount(0)
        self.products = products
        self.table.setRowCount(len(products))

        for index, product in enumerate(products):
            name = QTableWidgetItem(product["product_name"])
            calories = QTableWidgetItem(
                f'{product["calories_per_100g"]:.2f}'.rstrip("0").rstrip(".")
            )
            source = QTableWidgetItem(
                "Встроенный" if product["user_id"] is None else "Мой продукт"
            )

            self.table.setItem(index, 0, name)
            self.table.setItem(index, 1, calories)
            self.table.setItem(index, 2, source)

        self.count_label.setText(f"Найдено продуктов: {len(products)}")
        self.update_selection()

    def selected_product(self) -> Row | None:
        """Возвращает данные выбранного продукта или None."""

        indexes = self.table.selectionModel().selectedRows()
        if not indexes:
            return None

        return self.products[indexes[0].row()]

    def update_selection(self):
        """Отображает сведения о выбранном продукте."""

        product = self.selected_product()

        is_owned = product is not None and product["user_id"] == self.context.user_id

        self.edit_button.setEnabled(is_owned)
        self.delete_button.setEnabled(is_owned)

        if product is None:
            self.selection_label.setText("Выберите продукт в таблице")
            return

        access = "Только чтение" if product["user_id"] is None else "Личный продукт"
        self.selection_label.setText(f'Выбран продукт: {product["product_name"]} — {access}')

    def add_new_product(self):
        """Открывает диалог и сохраняет новый личный продукт."""

        dialog = ProductDialog(self)

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        product_name, calories = dialog.values()

        try:
            with closing(get_connection(self.context.db_path)) as connection:
                with connection:
                    add_product(connection, self.context.user_id, product_name, calories)

        except (ValueError, Error) as error:
            QMessageBox.critical(self, "Ошибка добавления", str(error))
            return

        self.refresh()

    def edit_selected_product(self):
        """Редактирует выбранный личный продукт."""

        product = self.selected_product()

        if product is None or product["user_id"] != self.context.user_id:
            return

        dialog = ProductDialog(
            self,
            title="Редактирование продукта",
            product_name=product["product_name"],
            calories_per_100g=product["calories_per_100g"]
        )

        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        product_name, calories = dialog.values()

        try:
            with closing(get_connection(self.context.db_path)) as connection:
                with connection:
                    update_product(connection, self.context.user_id,
                                   product["id"], product_name, calories)

        except (ValueError, Error) as error:
            QMessageBox.critical(self, "Ошибка редактирования", str(error))
            return

        self.refresh()

    def delete_selected_product(self):
        """Удаляет личный продукт после подтверждения пользователя."""

        product = self.selected_product()

        if product is None or product["user_id"] != self.context.user_id:
            return

        message = QMessageBox(self)
        message.setWindowTitle("Удаление продукта")
        message.setText(
            "Удалить выбранный продукт из справочника?\n"
            "Ранее внесённые записи дневника сохранятся."
        )
        message.setIcon(QMessageBox.Icon.Question)

        message.setStandardButtons(
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )

        message.button(QMessageBox.StandardButton.Yes).setText("Да")
        message.button(QMessageBox.StandardButton.No).setText("Нет")

        message.setDefaultButton(QMessageBox.StandardButton.No)

        answer = message.exec()

        if answer != QMessageBox.StandardButton.Yes.value:
            return

        try:
            with closing(get_connection(self.context.db_path)) as connection:
                with connection:
                    delete_product(connection, self.context.user_id, product["id"])

        except (ValueError, Error) as error:
            QMessageBox.critical(self, "Ошибка удаления", str(error))
            return

        self.refresh()
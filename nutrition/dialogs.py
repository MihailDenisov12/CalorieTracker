from contextlib import closing
from sqlite3 import Error, Row

from PySide6.QtCore import Qt, QDate
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QDoubleSpinBox,
    QFormLayout, QLabel, QLineEdit,
    QVBoxLayout, QListWidget, QComboBox, QPushButton, QMessageBox
)

from common.constants import MEAL_TYPES
from common.context import AppContext
from database.connection import get_connection
from nutrition.calculations import calculate_calories
from nutrition.products import add_product, get_products


# Верхние ограничения полей ввода
MAX_CALORIES_PER_100G = 1_000
MAX_PORTION_WEIGHT_G = 5_000


class ProductDialog(QDialog):
    """Общее окно добавления и редактирования продукта."""

    def __init__(self, parent=None, *, title="Добавление продукта",
                 product_name: str = "", calories_per_100g: float = 0.0):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setMinimumWidth(420)

        layout = QVBoxLayout(self)
        form = QFormLayout()

        self.name_input = QLineEdit(product_name)
        self.name_input.setPlaceholderText("Введите название продукта")

        self.calories_input = QDoubleSpinBox()
        self.calories_input.setDecimals(2)
        self.calories_input.setRange(0, max(MAX_CALORIES_PER_100G, calories_per_100g))
        self.calories_input.setSuffix(" ккал")
        self.calories_input.setValue(calories_per_100g)

        # При неизменённом поле сохраняем исходную точность калорийности.
        self.original_calories = calories_per_100g
        self.initial_spin_value = self.calories_input.value()

        form.addRow("Название продукта", self.name_input)
        form.addRow("Калорийность на 100 г", self.calories_input)

        self.error_label = QLabel("")
        self.error_label.setWordWrap(True)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save |
            QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setText("Сохранить")
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Отмена")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        layout.addLayout(form)
        layout.addWidget(self.error_label)
        layout.addWidget(self.buttons)

    def accept(self):
        """Закрывает окно с подтверждением только при корректном названии."""
        if not self.name_input.text().strip():
            self.error_label.setText("Введите название продукта")
            return

        super().accept()

    def values(self) -> tuple[str, float]:
        """Возвращает введённые данные после подтверждения."""
        calories = self.calories_input.value()
        if calories == self.initial_spin_value:
            calories = self.original_calories

        return self.name_input.text().strip(), calories


class AddFoodDialog(QDialog):
    """Выбор продукта и массы порции для добавления в дневник."""

    def __init__(self, products: list[Row], selected_date: str,
                 meal_type: str, context: AppContext, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Добавление в дневник")
        self.setMinimumWidth(480)

        self.context = context
        self.products = products
        self.filtered_products: list[Row] = []

        layout = QVBoxLayout(self)
        display_date = QDate.fromString(selected_date, "yyyy-MM-dd").toString("dd.MM.yyyy")
        layout.addWidget(QLabel(f"{display_date} — {MEAL_TYPES[meal_type]}"))

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Введите название продукта")

        self.product_list = QListWidget()
        self.product_list.setMinimumHeight(140)

        self.create_product_button = QPushButton("+ Создать новый продукт")
        self.create_product_button.clicked.connect(self.create_product)

        self.weight_input = QDoubleSpinBox()
        self.weight_input.setDecimals(2)
        self.weight_input.setRange(0.01, MAX_PORTION_WEIGHT_G)
        self.weight_input.setSuffix(" г")
        self.weight_input.setValue(100)

        self.calories_label = QLabel("—")
        self.calories_label.setStyleSheet("font-size: 24px; font-weight: bold;")

        self.error_label = QLabel("")
        self.error_label.setTextFormat(Qt.TextFormat.PlainText)
        self.error_label.setWordWrap(True)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save |
            QDialogButtonBox.StandardButton.Cancel
        )

        self.save_button = self.buttons.button(QDialogButtonBox.StandardButton.Save)
        self.save_button.setText("Добавить в дневник")
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Отмена")

        layout.addWidget(QLabel("Поиск продукта"))
        layout.addWidget(self.search_input)
        layout.addWidget(self.product_list, 1)
        layout.addWidget(self.create_product_button)

        form = QFormLayout()
        form.addRow("Масса порции", self.weight_input)
        form.addRow("Калорийность порции", self.calories_label)

        layout.addLayout(form)
        layout.addWidget(self.error_label)
        layout.addWidget(self.buttons)

        self.search_input.textChanged.connect(self.filter_products)
        self.product_list.currentRowChanged.connect(self.update_calories)
        self.weight_input.valueChanged.connect(self.update_calories)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        self.filter_products()

    def create_product(self):
        """Создаёт личный продукт и выбирает его в списке."""
        dialog = ProductDialog(self, product_name=self.search_input.text().strip())
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        name, calories = dialog.values()
        try:
            with closing(get_connection(self.context.db_path)) as connection:
                with connection:
                    product_id = add_product(connection, self.context.user_id, name, calories)
                    products = get_products(connection, self.context.user_id)
        except (Error, ValueError) as error:
            QMessageBox.critical(self, "Ошибка добавления продукта", str(error))
            return

        self.products = products
        if self.search_input.text() == name:
            self.filter_products()
        else:
            self.search_input.setText(name)

        for index, product in enumerate(self.filtered_products):
            if product["id"] == product_id:
                self.product_list.setCurrentRow(index)
                break

    def filter_products(self):
        """Обновляет список доступных продуктов по тексту поиска."""
        search = self.search_input.text().strip().casefold()

        self.product_list.clear()

        self.filtered_products = [
            product for product in self.products
            if search in product["product_name"].casefold()
        ]

        for product in self.filtered_products:
            source = "Встроенный" if product["user_id"] is None else "Мой продукт"
            calories = f'{product["calories_per_100g"]:.2f}'.rstrip("0").rstrip(".")

            self.product_list.addItem(
                f'{product["product_name"]} — {calories} ккал / 100 г ({source})'
            )

        self.product_list.setCurrentRow(-1)
        self.update_calories()

    def selected_product(self) -> Row | None:
        """Возвращает данные выбранного продукта или None."""
        row = self.product_list.currentRow()

        if row < 0:
            return None

        return self.filtered_products[row]

    def update_calories(self):
        """Пересчитывает калорийность порции при изменении продукта или массы."""
        product = self.selected_product()

        self.save_button.setEnabled(False)
        self.error_label.setText("")

        if product is None:
            self.calories_label.setText("—")

            if not self.filtered_products:
                self.error_label.setText("Продукты не найдены")

            return

        try:
            calories = calculate_calories(
                product["calories_per_100g"], self.weight_input.value()
            )

        except ValueError as error:
            self.calories_label.setText("—")
            self.error_label.setText(str(error))
            return

        text = f"{calories:.2f}".rstrip("0").rstrip(".")
        self.calories_label.setText(f"{text} ккал")

        self.save_button.setEnabled(True)

    def accept(self):
        """Подтверждает диалог только при корректной порции."""
        self.update_calories()

        if not self.save_button.isEnabled():
            if self.selected_product() is None and self.filtered_products:
                self.error_label.setText("Выберите продукт")

            return

        super().accept()

    def values(self) -> tuple[int, float]:
        """Возвращает идентификатор продукта и массу после подтверждения."""
        product = self.selected_product()

        if product is None:
            raise ValueError("Выберите продукт")

        return product["id"], self.weight_input.value()


class EditFoodDialog(QDialog):
    """Редактирование массы и приёма пищи без изменения истории продукта."""

    def __init__(self, record: Row, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Редактирование порции")
        self.setMinimumWidth(420)
        self.record = record

        layout = QVBoxLayout(self)
        form = QFormLayout()

        name_label = QLabel(record["product_name"])
        name_label.setTextFormat(Qt.TextFormat.PlainText)
        name_label.setWordWrap(True)

        calories = f'{record["calories_per_100g"]:.2f}'.rstrip("0").rstrip(".")

        form.addRow("Продукт", name_label)
        form.addRow("Калорийность на 100 г", QLabel(f"{calories} ккал"))

        self.meal_input = QComboBox()

        for meal_type, meal_name in MEAL_TYPES.items():
            self.meal_input.addItem(meal_name, meal_type)

        self.meal_input.setCurrentIndex(
            self.meal_input.findData(record["meal_type"])
        )

        self.weight_input = QDoubleSpinBox()
        self.weight_input.setDecimals(2)
        self.weight_input.setRange(0.01, max(MAX_PORTION_WEIGHT_G, record["weight_g"]))
        self.weight_input.setSuffix(" г")
        self.weight_input.setValue(record["weight_g"])
        self.initial_spin_value = self.weight_input.value()

        self.calories_label = QLabel("—")
        self.calories_label.setStyleSheet("font-size: 24px; font-weight: bold;")

        form.addRow("Приём пищи", self.meal_input)
        form.addRow("Масса порции", self.weight_input)
        form.addRow("Калорийность порции", self.calories_label)

        self.buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save |
            QDialogButtonBox.StandardButton.Cancel
        )
        self.buttons.button(QDialogButtonBox.StandardButton.Save).setText("Сохранить")
        self.buttons.button(QDialogButtonBox.StandardButton.Cancel).setText("Отмена")

        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        self.weight_input.valueChanged.connect(self.update_calories)

        layout.addLayout(form)
        layout.addWidget(self.buttons)

        self.update_calories()

    def values(self) -> tuple[float, str]:
        """Возвращает массу и ключ выбранного приёма пищи."""
        weight = self.weight_input.value()

        if weight == self.initial_spin_value:
            weight = self.record["weight_g"]

        return weight, self.meal_input.currentData()

    def update_calories(self):
        """Пересчитывает порцию по сохранённой калорийности продукта."""
        weight, _ = self.values()

        calories = calculate_calories(
            self.record["calories_per_100g"], weight
        )

        text = f"{calories:.2f}".rstrip("0").rstrip(".")
        self.calories_label.setText(f"{text} ккал")
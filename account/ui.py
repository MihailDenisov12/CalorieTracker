"""Страница профиля."""
import sqlite3

from PySide6.QtWidgets import (
    QComboBox, QFormLayout, QLabel, QPushButton, QSpinBox, QVBoxLayout,
)

from account.profile import load_profile, save_profile
from common import constants
from common.pages import BasePage

ACTIVITY_LABELS = getattr(constants, "ACTIVITY_TYPES", {
    "sedentary": "Сидячий образ жизни",
    "light": "Лёгкая активность",
    "moderate": "Умеренная активность",
    "high": "Высокая активность",
    "very_high": "Очень высокая активность",
})
NOT_SET = "Не указано"


class ProfilePage(BasePage):
    def __init__(self, context):
        super().__init__(context)
        heading = QLabel("Профиль")
        heading.setObjectName("pageTitle")

        self.sex_box = self._combo(constants.SEX_TYPES)
        self.activity_box = self._combo(ACTIVITY_LABELS)
        self.age_box = self._spin(120, " лет")
        self.height_box = self._spin(260, " см")
        self.weight_label = QLabel()
        self.tdee_label = QLabel()
        self.message = QLabel()
        self.save_button = QPushButton("Сохранить")
        self.cancel_button = QPushButton("Отменить изменения")

        form = QFormLayout()
        form.addRow("Пользователь", QLabel(context.login))
        form.addRow("Пол", self.sex_box)
        form.addRow("Возраст", self.age_box)
        form.addRow("Рост", self.height_box)
        form.addRow("Активность", self.activity_box)
        form.addRow("Последний вес", self.weight_label)
        form.addRow("Расход энергии (TDEE)", self.tdee_label)

        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addLayout(form)
        layout.addWidget(self.save_button)
        layout.addWidget(self.cancel_button)
        layout.addWidget(self.message)
        layout.addStretch()

        self.save_button.clicked.connect(self.save)
        self.cancel_button.clicked.connect(self.refresh)
        self.refresh()

    @staticmethod
    def _combo(items):
        box = QComboBox()
        box.addItem(NOT_SET, None)
        for key, label in items.items():
            box.addItem(label, key)
        return box

    @staticmethod
    def _spin(maximum, suffix):
        box = QSpinBox()
        box.setRange(0, maximum)
        box.setSuffix(suffix)
        box.setSpecialValueText(NOT_SET)
        return box

    def _show_tdee(self, tdee):
        self.tdee_label.setText(
            "Нет данных" if tdee is None else f"{tdee:.0f} ккал/сутки"
        )

    def refresh(self):
        self.message.clear()
        try:
            data = load_profile(self.context.db_path, self.context.user_id)
        except (sqlite3.Error, ValueError) as error:
            self.message.setText(f"Не удалось загрузить профиль: {error}")
            return
        for box, key in ((self.sex_box, "sex"),
                         (self.activity_box, "activity_level")):
            box.setCurrentIndex(max(box.findData(data[key]), 0))
        self.age_box.setValue(int(data["age"] or 0))
        self.height_box.setValue(round(data["height_cm"] or 0))
        weight = data["weight_kg"]
        self.weight_label.setText(
            "Нет данных" if weight is None else f"{weight:.1f} кг"
        )
        self._show_tdee(data["tdee"])

    def save(self):
        try:
            tdee = save_profile(
                self.context.db_path,
                self.context.user_id,
                self.sex_box.currentData(),
                self.age_box.value() or None,
                self.height_box.value() or None,
                self.activity_box.currentData(),
            )
        except (sqlite3.Error, ValueError) as error:
            self.message.setText(f"Не удалось сохранить: {error}")
            return
        self._show_tdee(tdee)
        self.message.setText("Профиль сохранён.")


def create_profile_page(context):
    return ProfilePage(context)

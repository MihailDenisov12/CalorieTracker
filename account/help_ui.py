"""Страница справки."""
from PySide6.QtWidgets import QLabel, QTextBrowser, QVBoxLayout

from common.pages import BasePage

HELP_HTML = """
<h3>Вход и профиль</h3>
<p>Для регистрации нажмите «Создать аккаунт», введите логин и дважды пароль.
В профиле укажите пол, возраст (лет), рост (см) и активность.</p>
<h3>Дневник питания</h3>
<p>Выберите дату (сегодня или прошедшую), добавьте продукт, массу порции
в граммах и приём пищи. Заполненный день можно отметить завершённым.</p>
<h3>Продукты</h3>
<p>Калорийность указывается в ккал на 100 г. Изменять и удалять можно только
свои продукты.</p>
<h3>Цель по калориям</h3>
<p>Задаётся в разделе энергетического баланса. TDEE — расчётный расход
энергии за сутки; для расчёта нужны заполненный профиль и вес.</p>
<h3>Вес</h3>
<p>Взвешивания и целевой вес вносятся в разделе прогресса (кг).</p>
"""


class HelpPage(BasePage):
    def __init__(self, context):
        super().__init__(context)
        heading = QLabel("Справка")
        heading.setObjectName("pageTitle")
        browser = QTextBrowser()
        browser.setHtml(HELP_HTML)
        layout = QVBoxLayout(self)
        layout.addWidget(heading)
        layout.addWidget(browser)

    def refresh(self):
        pass


def create_help_page(context):
    return HelpPage(context)

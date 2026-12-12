from PySide6.QtCore import Signal, Qt
from PySide6.QtWidgets import (
    QMainWindow,
    QWidget,
    QFrame,
    QLabel,
    QPushButton,
    QListWidget,
    QStackedWidget,
    QHBoxLayout,
    QVBoxLayout
)

from common.constants import APP_NAME, WINDOW_WIDTH, WINDOW_HEIGHT
from common.context import AppContext
from common.pages import PlaceholderPage

from nutrition.ui import create_diary_page, create_products_page
from analytics.ui import create_energy_page, create_progress_page
from account.ui import create_profile_page


def create_help_page(context: AppContext):
    return PlaceholderPage(context, "Справка")


PAGE_FACTORIES = {
    "diary": ("Дневник питания", create_diary_page),
    "products": ("Справочник продуктов", create_products_page),
    "energy": ("Энергетический баланс", create_energy_page),
    "progress": ("Анализ прогресса", create_progress_page),
    "profile": ("Персональный профиль", create_profile_page),
    "help": ("Справка", create_help_page)
}


class MainWindow(QMainWindow):
    logout_requested = Signal()

    def __init__(self, context: AppContext):
        super().__init__()

        self.context = context

        self.setWindowTitle(APP_NAME)
        self.resize(WINDOW_WIDTH, WINDOW_HEIGHT)

        central_widget = QWidget()
        main_layout = QHBoxLayout(central_widget)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        self.sidebar = QFrame()
        self.sidebar.setObjectName("sidebar")
        self.sidebar.setFixedWidth(240)

        sidebar_layout = QVBoxLayout(self.sidebar)
        sidebar_layout.setContentsMargins(16, 20, 16, 20)

        title = QLabel(APP_NAME)
        title.setObjectName("sidebarTitle")

        self.navigation = QListWidget()
        self.navigation.setObjectName("navigation")

        user_label = QLabel(f"Пользователь: {context.login}")
        user_label.setObjectName("sidebarUser")
        user_label.setTextFormat(Qt.TextFormat.PlainText)

        logout_button = QPushButton("Выйти")
        logout_button.clicked.connect(self.request_logout)

        sidebar_layout.addWidget(title)
        sidebar_layout.addWidget(self.navigation, 1)
        sidebar_layout.addWidget(user_label)
        sidebar_layout.addWidget(logout_button)

        self.pages = QStackedWidget()

        for page_title, factory in PAGE_FACTORIES.values():
            self.navigation.addItem(page_title)

            page = factory(context)
            self.pages.addWidget(page)

        main_layout.addWidget(self.sidebar)
        main_layout.addWidget(self.pages, 1)

        self.setCentralWidget(central_widget)

        self.navigation.currentRowChanged.connect(self.change_page)
        self.navigation.setCurrentRow(0)

    def change_page(self, index):
        if index < 0:
            return

        self.pages.setCurrentIndex(index)
        self.pages.currentWidget().refresh()

    def request_logout(self):
        self.logout_requested.emit()

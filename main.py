import sys

from pathlib import Path

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt

from account.auth_ui import LoginWindow
from common.context import AppContext
from common.main_window import MainWindow
from common.styles import APP_STYLE
from database.connection import (
    DATABASE_PATH,
    initialize_database,
    seed_database
)


class ApplicationController:
    """Управляет переходами между авторизацией и главным окном."""

    def __init__(self, db_path: Path):
        self.db_path = db_path
        self.window = None

    def replace_window(self, new_window):
        """Показывает новое окно и освобождает предыдущее."""

        old_window = self.window
        self.window = new_window

        # Сначала показываем новое окно, чтобы Qt не завершил приложение.
        new_window.show()

        if old_window is not None:
            old_window.close()
            old_window.deleteLater()

    def show_login(self):
        window = LoginWindow(self.db_path)
        window.authenticated.connect(self.show_main)
        self.replace_window(window)

    def show_main(self, context: AppContext):
        window = MainWindow(context)
        window.logout_requested.connect(self.show_login)
        self.replace_window(window)


def run_application(db_path: Path, argv):
    """Запускает приложение с указанной базой данных."""

    initialize_database(db_path)
    seed_database(db_path)

    app = QApplication(argv)
    app.styleHints().setColorScheme(Qt.ColorScheme.Light)
    app.setStyleSheet(APP_STYLE)

    controller = ApplicationController(db_path)
    controller.show_login()

    return app.exec()


def main():
    """Запускает приложение с основной базой данных."""

    sys.exit(run_application(DATABASE_PATH, sys.argv))

if __name__ == "__main__":
    main()

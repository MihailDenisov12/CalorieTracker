import sys

from PySide6.QtWidgets import QApplication, QMainWindow, QLabel

from database.connection import initialize_database, seed_database
from common.constants import APP_NAME, WINDOW_WIDTH, WINDOW_HEIGHT
from common.styles import APP_STYLE


def main():
    """Инициализирует базу данных и запускает приложение."""

    initialize_database()
    seed_database()

    app = QApplication(sys.argv)
    app.setStyleSheet(APP_STYLE)

    window = QMainWindow()
    window.setWindowTitle(APP_NAME)
    window.resize(WINDOW_WIDTH, WINDOW_HEIGHT)

    # Временное окно до подключения авторизации и основных разделов.
    label = QLabel(APP_NAME)
    label.setObjectName("pageTitle")

    window.setCentralWidget(label)
    window.show()

    # Цикл событий работает до завершения приложения.
    sys.exit(app.exec())


if __name__ == "__main__":
    main()

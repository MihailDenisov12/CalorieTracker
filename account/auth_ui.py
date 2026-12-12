from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QWidget, QLabel, QPushButton, QVBoxLayout

from common.constants import APP_NAME
from common.context import AppContext


class LoginWindow(QWidget):
    """Окно входа, передающее контекст после успешной авторизации."""

    authenticated = Signal(object)

    def __init__(self, db_path: Path):
        super().__init__()
        self.db_path = db_path

        self.setWindowTitle(f"{APP_NAME} — Вход")
        self.resize(420, 300)

        layout = QVBoxLayout(self)

        heading = QLabel("Вход в приложение")
        heading.setObjectName("pageTitle")
        description = QLabel("Авторизация находится в разработке")

        close_button = QPushButton("Закрыть")
        close_button.clicked.connect(self.close)

        layout.addWidget(heading)
        layout.addWidget(description)
        layout.addStretch()
        layout.addWidget(close_button)

    def complete_login(self, user_id: int, login: str):
        """Передаёт контекст после проверки учётных данных."""

        # Вызывать только после успешной проверки логина и пароля.
        context = AppContext(user_id, login, self.db_path)
        self.authenticated.emit(context)

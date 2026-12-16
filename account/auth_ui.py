"""Окно входа и регистрации."""
from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFormLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget,
)

from account.auth import AuthError, authenticate, register_user
from common.context import AppContext
from common.styles import APP_STYLE


class LoginWindow(QWidget):
    authenticated = Signal(object)

    def __init__(self, db_path):
        super().__init__()
        self.db_path = db_path
        self.is_registration = False
        self.setWindowTitle("CalorieTracker")
        self.setStyleSheet(APP_STYLE)
        self.setMinimumWidth(380)

        self.heading = QLabel()
        self.heading.setObjectName("pageTitle")
        self.login_edit = QLineEdit()
        self.password_edit = QLineEdit()
        self.confirm_edit = QLineEdit()
        for field in (self.password_edit, self.confirm_edit):
            field.setEchoMode(QLineEdit.EchoMode.Password)
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.submit_button = QPushButton()
        self.switch_button = QPushButton()

        self.form = QFormLayout()
        self.form.addRow("Логин", self.login_edit)
        self.form.addRow("Пароль", self.password_edit)
        self.form.addRow("Повторите пароль", self.confirm_edit)

        layout = QVBoxLayout(self)
        layout.addWidget(self.heading)
        layout.addLayout(self.form)
        layout.addWidget(self.message)
        layout.addWidget(self.submit_button)
        layout.addWidget(self.switch_button)
        layout.addStretch()

        self.submit_button.clicked.connect(self.submit)
        self.switch_button.clicked.connect(self.toggle_mode)
        for field in (self.login_edit, self.password_edit, self.confirm_edit):
            field.returnPressed.connect(self.submit)
        self._apply_mode()

    def _apply_mode(self):
        registration = self.is_registration
        self.heading.setText("Регистрация" if registration else "Вход")
        self.submit_button.setText(
            "Зарегистрироваться" if registration else "Войти"
        )
        self.switch_button.setText(
            "Уже есть аккаунт" if registration else "Создать аккаунт"
        )
        self.form.setRowVisible(self.confirm_edit, registration)
        self.password_edit.clear()
        self.confirm_edit.clear()
        self.message.clear()

    def toggle_mode(self):
        self.is_registration = not self.is_registration
        self._apply_mode()

    def submit(self):
        login = self.login_edit.text()
        password = self.password_edit.text()
        try:
            if self.is_registration:
                register_user(
                    self.db_path, login, password, self.confirm_edit.text()
                )
            user_id, user_login = authenticate(self.db_path, login, password)
        except AuthError as error:
            self.message.setText(str(error))
            return
        self.password_edit.clear()
        self.confirm_edit.clear()
        self.complete_login(user_id, user_login)

    def complete_login(self, user_id, login):
        self.authenticated.emit(
            AppContext(user_id=user_id, login=login, db_path=self.db_path)
        )

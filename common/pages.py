from PySide6.QtWidgets import QWidget, QLabel, QVBoxLayout

from common.context import AppContext


class BasePage(QWidget):
    """Общая основа разделов с контекстом пользователя."""

    def __init__(self, context: AppContext):
        super().__init__()

        self.context = context

    def refresh(self):
        """Обновляет данные при открытии страницы; реализуется в наследниках."""

        pass


class PlaceholderPage(BasePage):
    """Временная страница до реализации функционального раздела."""

    def __init__(self, context: AppContext, title: str):
        super().__init__(context)

        layout = QVBoxLayout(self)

        heading = QLabel(title)
        heading.setObjectName("pageTitle")

        description = QLabel("Раздел находится в разработке")

        layout.addWidget(heading)
        layout.addWidget(description)
        # Свободное место внизу удерживает содержимое у верхнего края.
        layout.addStretch()

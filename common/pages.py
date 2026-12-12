
from PySide6.QtWidgets import QWidget, QLabel, QVBoxLayout

from common.context import AppContext


class BasePage(QWidget):
    def __init__(self, context: AppContext):
        super().__init__()

        self.context = context

    def refresh(self):
        pass


class PlaceholderPage(BasePage):
    def __init__(self, context: AppContext, title: str):
        super().__init__(context)

        layout = QVBoxLayout(self)

        heading = QLabel(title)
        heading.setObjectName("pageTitle")

        description = QLabel("Раздел находится в разработке")

        layout.addWidget(heading)
        layout.addWidget(description)
        layout.addStretch()

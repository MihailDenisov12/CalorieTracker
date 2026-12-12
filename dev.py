import sys
import argparse

from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtWidgets import QApplication

from common.styles import APP_STYLE
from common.constants import APP_NAME, WINDOW_WIDTH, WINDOW_HEIGHT
from common.main_window import MainWindow, PAGE_FACTORIES
from common.demo import create_demo_context


def main():
    """Запускает приложение или отдельную страницу в режиме разработки."""

    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--page",
        choices=tuple(PAGE_FACTORIES),
        help="Раздел для запуска"
    )

    args = parser.parse_args()

    # Используем временную БД, не затрагивая данные пользователей
    with TemporaryDirectory() as directory:
        db_path = Path(directory) / "dev_calorie_tracker.db"

        context = create_demo_context(db_path)

        # Аргументы --page уже обработаны и не передаются Qt.
        app = QApplication([sys.argv[0]])
        app.setStyleSheet(APP_STYLE)

        # Запускаем главное окно или отдельно выбранный раздел
        if args.page is None:
            window = MainWindow(context)
            # В режиме разработки выход просто закрывает окно.
            window.logout_requested.connect(window.close)
        else:
            title, factory = PAGE_FACTORIES[args.page]

            window = factory(context)
            window.setWindowTitle(f"{APP_NAME} — {title}")
            window.resize(WINDOW_WIDTH, WINDOW_HEIGHT)
            window.refresh()

        window.show()

        return app.exec()


if __name__ == "__main__":
    sys.exit(main())

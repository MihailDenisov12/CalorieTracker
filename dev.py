
import sys
import argparse

from pathlib import Path
from tempfile import TemporaryDirectory

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import Qt

from common.styles import APP_STYLE
from common.constants import APP_NAME, WINDOW_WIDTH, WINDOW_HEIGHT
from common.main_window import MainWindow, PAGE_FACTORIES
from common.demo import create_demo_context
from main import run_application


def main():
    """Запускает приложение или отдельную страницу в режиме разработки."""

    parser = argparse.ArgumentParser()

    mode = parser.add_mutually_exclusive_group()

    mode.add_argument(
        "--page",
        choices=tuple(PAGE_FACTORIES),
        help="Раздел для запуска"
    )

    mode.add_argument(
        "--auth",
        action="store_true",
        help="Запуск авторизации с временной БД"
    )

    args = parser.parse_args()

    # Используем временную БД, не затрагивая данные пользователей
    with TemporaryDirectory() as directory:
        db_path = Path(directory) / "dev_calorie_tracker.db"

        # Авторизация проверяется на пустой БД без демо-аккаунта.
        if args.auth:
            return run_application(db_path, [sys.argv[0]])

        context = create_demo_context(db_path)

        # Аргументы --page уже обработаны и не передаются Qt.
        app = QApplication([sys.argv[0]])
        app.styleHints().setColorScheme(Qt.ColorScheme.Light)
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

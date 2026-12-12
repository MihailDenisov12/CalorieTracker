import sys
import argparse

from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import closing

from PySide6.QtWidgets import QApplication

from common.context import AppContext
from common.styles import APP_STYLE
from common.constants import APP_NAME, WINDOW_WIDTH, WINDOW_HEIGHT
from common.main_window import MainWindow, PAGE_FACTORIES

from database.connection import (
    get_connection,
    initialize_database,
    seed_database
)


def create_demo_context(db_path: Path):
    initialize_database(db_path)
    seed_database(db_path)

    with closing(get_connection(db_path)) as connection:
        cursor = connection.execute(
            """
            INSERT INTO users (login, password_hash)
            VALUES (?, ?)
            """,
            ("test", "dummy_hash")
        )

        user_id = cursor.lastrowid
        connection.commit()

    return AppContext(
        user_id=user_id,
        login="test",
        db_path=db_path
    )


def main():
    parser = argparse.ArgumentParser()

    parser.add_argument(
        "--page",
        choices=tuple(PAGE_FACTORIES),
        help="Раздел для запуска"
    )

    args = parser.parse_args()

    with TemporaryDirectory() as directory:
        db_path = Path(directory) / "dev_calorie_tracker.db"

        context = create_demo_context(db_path)

        app = QApplication([sys.argv[0]])
        app.setStyleSheet(APP_STYLE)

        if args.page is None:
            window = MainWindow(context)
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

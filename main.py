import sys

from PySide6.QtWidgets import QApplication, QMainWindow, QLabel
from database.connection import initialize_database, seed_database

def main():
    initialize_database()
    seed_database()

    app = QApplication(sys.argv)

    window = QMainWindow()
    window.setWindowTitle("CalorieTracker")
    window.resize(1280, 800)

    label = QLabel("CalorieTracker")
    window.setCentralWidget(label)

    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
import sys

from PySide6.QtWidgets import QApplication, QMainWindow, QLabel


def main():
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
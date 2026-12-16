APP_STYLE = """
/* Фон окон и базовая типографика */
QMainWindow, QDialog {
    background-color: #F5F6F8;
}

QWidget {
    font-family: "Segoe UI";
    font-size: 14px;
    color: #1E293B;
}

/* Текстовые элементы и заголовки с objectName pageTitle */
QLabel {
    background-color: transparent;
}

QLabel#pageTitle {
    font-size: 24px;
    font-weight: bold;
}

/* Кнопки и их состояния */
QPushButton {
    background-color: #387565;
    color: white;
    border: none;
    border-radius: 6px;
    padding: 8px 16px;
}

QPushButton:hover {
    background-color: #2C6254;
}

QPushButton:pressed {
    background-color: #183B36;
}

QPushButton:disabled {
    background-color: #CBD5E1;
    color: #64748B;
}

/* Поля ввода и оформление при получении фокуса */
QLineEdit, QComboBox, QSpinBox,
QDoubleSpinBox, QDateEdit {
    background-color: white;
    border: 1px solid #DCE2E7;
    border-radius: 6px;
    padding: 8px;
}

QLineEdit:focus, QComboBox:focus,
QSpinBox:focus, QDoubleSpinBox:focus,
QDateEdit:focus {
    border: 1px solid #387565;
}

/* Таблицы и списки в диалоговых окнах */
QTableWidget, QDialog QListWidget {
    background-color: white;
    alternate-background-color: #E6ECEF;
    border: 1px solid #A8B9C2;
    border-radius: 6px;
    selection-background-color: #BFDCCD;
    selection-color: #1E293B;
}

QTableWidget {
    gridline-color: #C4D0D5;
}

QDialog QListWidget {
    qproperty-alternatingRowColors: true;
}

QHeaderView::section {
    background-color: #E8EEEB;
    color: #1E293B;
    padding: 8px;
    border: none;
    font-weight: bold;
}

/* Индикаторы заполнения цели */
QProgressBar {
    background-color: #E6ECEF;
    border: 1px solid #A8B9C2;
    border-radius: 6px;
    min-height: 22px;
    text-align: center;
    color: #1E293B;
    font-weight: bold;
}

QProgressBar::chunk {
    background-color: #BFDCCD;
    border-radius: 5px;
}

/* Боковая панель и навигация */
QFrame#sidebar {
    background-color: #183B36;
}

QLabel#sidebarTitle {
    color: white;
    font-size: 20px;
    font-weight: bold;
}

QLabel#sidebarUser {
    color: #DDECE6;
}

QListWidget#navigation {
    background-color: #183B36;
    color: white;
    border: none;
    outline: none;
}

QListWidget#navigation::item {
    padding: 12px 8px;
    border-radius: 6px;
}

QListWidget#navigation::item:hover {
    background-color: #2C6254;
}

QListWidget#navigation::item:selected {
    background-color: #387565;
    color: white;
}

/* Контейнеры информационных карточек */
QFrame#card {
    background-color: white;
    border: 1px solid #DCE2E7;
    border-radius: 8px;
}
"""

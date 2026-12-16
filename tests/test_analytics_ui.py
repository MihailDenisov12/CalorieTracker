"""GUI-тесты страниц «Энергетический баланс» и «Анализ прогресса»."""

from contextlib import closing
from datetime import date, timedelta

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QMessageBox, QPushButton

import analytics.ui as analytics_ui
from analytics.ui import create_energy_page, create_progress_page
from analytics.weight import get_target_weight, get_weight_records
from common.context import AppContext
from common.energy import get_energy_settings, recalculate_tdee
from database.connection import get_connection, initialize_database


@pytest.fixture
def analytics_context(tmp_path):
    """Создаёт временную БД с пользователем, питанием и взвешиваниями."""

    db_path = tmp_path / "analytics_ui.db"
    initialize_database(db_path)

    today = date.today()
    day_minus_3 = (today - timedelta(days=3)).isoformat()
    day_minus_1 = (today - timedelta(days=1)).isoformat()
    today_iso = today.isoformat()

    with closing(get_connection(db_path)) as connection:
        with connection:
            cursor = connection.execute(
                """
                INSERT INTO users (
                    login, password_hash, sex, age, height_cm,
                    activity_level, target_weight
                )
                VALUES ('demo', 'hash', 'male', 30, 180.0, 'light', 80.0)
                """
            )
            user_id = int(cursor.lastrowid)

            connection.execute(
                """
                INSERT INTO weight_records (user_id, record_date, weight_kg)
                VALUES (?, ?, 86.2), (?, ?, 85.4)
                """,
                (user_id, day_minus_3, user_id, today_iso),
            )
            recalculate_tdee(connection, user_id, day_minus_3)
            connection.execute(
                """
                UPDATE energy_settings
                SET calorie_target = 2200.0
                WHERE user_id = ? AND effective_date = ?
                """,
                (user_id, day_minus_3),
            )

            # Завершённый прошлый день и незавершённый текущий.
            day1 = int(
                connection.execute(
                    """
                    INSERT INTO diary_days (user_id, diary_date, is_completed)
                    VALUES (?, ?, 1)
                    """,
                    (user_id, day_minus_1),
                ).lastrowid
            )
            connection.execute(
                """
                INSERT INTO food_records (
                    day_id, product_id, product_name,
                    calories_per_100g, weight_g, meal_type
                )
                VALUES (?, NULL, 'Обед', 200.0, 1000.0, 'lunch')
                """,
                (day1,),
            )

            day2 = int(
                connection.execute(
                    """
                    INSERT INTO diary_days (user_id, diary_date, is_completed)
                    VALUES (?, ?, 0)
                    """,
                    (user_id, today_iso),
                ).lastrowid
            )
            connection.execute(
                """
                INSERT INTO food_records (
                    day_id, product_id, product_name,
                    calories_per_100g, weight_g, meal_type
                )
                VALUES (?, NULL, 'Завтрак', 172.0, 1000.0, 'breakfast')
                """,
                (day2,),
            )

    return AppContext(user_id=user_id, login="demo", db_path=db_path)


def test_energy_page_displays_metrics_and_switches_dates(
    qtbot, analytics_context
):
    page = create_energy_page(analytics_context)
    qtbot.addWidget(page)

    assert page.consumed_card.value_label.text() == "1 720 ккал"
    assert page.target_card.value_label.text() == "2 200 ккал"
    assert page.balance_card.hint_label.text() == "Предварительно"
    assert "2 000 ккал/сутки" in page.avg_calories_label.text()
    assert page.calorie_chart.has_data is True

    # Переходим на предыдущий завершённый день.
    qtbot.mouseClick(page.prev_date_button, Qt.MouseButton.LeftButton)
    assert page.consumed_card.value_label.text() == "2 000 ккал"
    assert page.balance_card.hint_label.text() == "Учёт завершён"


def test_energy_page_updates_calorie_target(
    qtbot, analytics_context, monkeypatch
):
    page = create_energy_page(analytics_context)
    qtbot.addWidget(page)

    class _AcceptedTargetDialog:
        def __init__(self, current_target, parent=None):
            self.target_value = 2050.0

        def exec(self):
            return QDialog.DialogCode.Accepted

    monkeypatch.setattr(
        analytics_ui, "_CalorieTargetDialog", _AcceptedTargetDialog
    )

    qtbot.mouseClick(page.change_target_button, Qt.MouseButton.LeftButton)
    assert page.target_card.value_label.text() == "2 050 ккал"

    with closing(get_connection(analytics_context.db_path)) as connection:
        settings = get_energy_settings(
            connection,
            analytics_context.user_id,
            date.today().isoformat(),
        )
    assert settings["calorie_target"] == pytest.approx(2050.0)


def test_progress_page_displays_initial_state(qtbot, analytics_context):
    page = create_progress_page(analytics_context)
    qtbot.addWidget(page)

    assert page.current_weight_card.value_label.text() == "85,4 кг"
    assert page.target_weight_card.value_label.text() == "80,0 кг"
    assert page.period_change_card.value_label.text() == "−0,8 кг"
    assert page.to_target_card.value_label.text() == "5,4 кг"
    assert page.weight_table.rowCount() == 2
    assert page.weight_chart.has_data is True
    assert page.calorie_chart.has_data is True


def test_progress_page_add_duplicate_and_invalid_weight(
    qtbot, analytics_context, monkeypatch
):
    page = create_progress_page(analytics_context)
    qtbot.addWidget(page)

    warnings = []
    monkeypatch.setattr(
        QMessageBox,
        "warning",
        lambda *args, **kwargs: warnings.append(args),
    )

    # Некорректный вес отклоняется с предупреждением.
    page.add_weight_input.setText("-5")
    qtbot.mouseClick(page.add_weight_button, Qt.MouseButton.LeftButton)
    assert len(warnings) == 1
    assert page.current_weight_card.value_label.text() == "85,4 кг"

    # Повтор на сегодняшнюю дату: пользователь отказывается от замены.
    monkeypatch.setattr(
        QMessageBox,
        "exec",
        lambda *args, **kwargs: QMessageBox.StandardButton.No.value,
    )
    page.add_weight_input.setText("84,9")
    qtbot.mouseClick(page.add_weight_button, Qt.MouseButton.LeftButton)
    assert page.current_weight_card.value_label.text() == "85,4 кг"

    # Повтор на сегодняшнюю дату: пользователь подтверждает замену.
    monkeypatch.setattr(
        QMessageBox,
        "exec",
        lambda *args, **kwargs: QMessageBox.StandardButton.Yes.value,
    )
    page.add_weight_input.setText("84,9")
    qtbot.mouseClick(page.add_weight_button, Qt.MouseButton.LeftButton)
    assert page.add_weight_input.text() == ""
    assert page.current_weight_card.value_label.text() == "84,9 кг"
    assert page.period_change_card.value_label.text() == "−1,3 кг"


def test_progress_page_delete_record_and_change_target(
    qtbot, analytics_context, monkeypatch
):
    page = create_progress_page(analytics_context)
    qtbot.addWidget(page)

    # Удаляем самую свежую запись (верхняя строка таблицы).
    monkeypatch.setattr(
        QMessageBox,
        "exec",
        lambda *args, **kwargs: QMessageBox.StandardButton.Yes.value,
    )
    actions_widget = page.weight_table.cellWidget(0, 2)
    delete_button = next(
        btn
        for btn in actions_widget.findChildren(QPushButton)
        if btn.text() == "Удалить"
    )
    qtbot.mouseClick(delete_button, Qt.MouseButton.LeftButton)

    assert page.weight_table.rowCount() == 1
    assert page.current_weight_card.value_label.text() == "86,2 кг"
    assert page.period_change_card.value_label.text() == "Нет данных"

    with closing(get_connection(analytics_context.db_path)) as connection:
        records = get_weight_records(connection, analytics_context.user_id)
    assert len(records) == 1

    # Изменяем целевой вес через диалог.
    class _AcceptedWeightTargetDialog:
        def __init__(self, current_target, parent=None):
            self.target_weight = 78.5

        def exec(self):
            return QDialog.DialogCode.Accepted

    monkeypatch.setattr(
        analytics_ui, "_TargetWeightDialog", _AcceptedWeightTargetDialog
    )
    qtbot.mouseClick(page.change_target_button, Qt.MouseButton.LeftButton)
    assert page.target_weight_card.value_label.text() == "78,5 кг"

    with closing(get_connection(analytics_context.db_path)) as connection:
        assert get_target_weight(
            connection, analytics_context.user_id
        ) == pytest.approx(78.5)
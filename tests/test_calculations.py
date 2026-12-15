import pytest

from nutrition.calculations import calculate_calories


def test_calculate_calories():
    """Проверяет расчёт калорийности обычной порции."""
    assert calculate_calories(165, 250) == 412.5


def test_fractional_values():
    """Проверяет расчёт с дробными значениями."""
    assert calculate_calories(12.3, 45.6) == pytest.approx(5.6088)


def test_zero_calories():
    """Проверяет допустимость продуктов с нулевой калорийностью."""
    assert calculate_calories(0, 250) == 0


def test_negative_calories():
    """Проверяет запрет отрицательной калорийности."""
    with pytest.raises(ValueError):
        calculate_calories(-100, 250)


def test_zero_weight():
    """Проверяет запрет нулевой массы порции."""
    with pytest.raises(ValueError):
        calculate_calories(165, 0)


def test_negative_weight():
    """Проверяет запрет отрицательной массы порции."""
    with pytest.raises(ValueError):
        calculate_calories(165, -50)


def test_nan_calories():
    """Проверяет запрет неопределённой калорийности."""
    with pytest.raises(ValueError):
        calculate_calories(float("nan"), 250)


def test_infinite_weight():
    """Проверяет запрет бесконечной массы порции."""
    with pytest.raises(ValueError):
        calculate_calories(165, float("inf"))
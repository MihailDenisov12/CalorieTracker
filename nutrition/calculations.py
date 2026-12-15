from math import isfinite


def calculate_calories(calories_per_100g: float, weight_g: float) -> float:
    """Рассчитывает калорийность порции по её массе в граммах."""

    if not isfinite(calories_per_100g) or calories_per_100g < 0:
        raise ValueError("Калорийность должна быть конечным неотрицательным числом")

    if not isfinite(weight_g) or weight_g <= 0:
        raise ValueError("Масса порции должна быть конечным положительным числом")

    return calories_per_100g * weight_g / 100
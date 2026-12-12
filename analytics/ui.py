# Точки подключения страниц аналитики к главному окну.
# Заглушки заменяются готовыми страницами без изменения сигнатур функций.

from common.context import AppContext
from common.pages import PlaceholderPage


def create_energy_page(context: AppContext):
    return PlaceholderPage(context, "Энергетический баланс")


def create_progress_page(context: AppContext):
    return PlaceholderPage(context, "Анализ прогресса")

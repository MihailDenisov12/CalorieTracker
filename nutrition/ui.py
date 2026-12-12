# Точки подключения страниц питания к главному окну.
# Заглушки заменяются готовыми страницами без изменения сигнатур функций.

from common.context import AppContext
from common.pages import PlaceholderPage


def create_diary_page(context: AppContext):
    return PlaceholderPage(context, "Дневник питания")


def create_products_page(context: AppContext):
    return PlaceholderPage(context, "Справочник продуктов")

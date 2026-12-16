# Точки подключения страниц питания к главному окну.

from common.context import AppContext
from nutrition.diary_ui import DiaryPage
from nutrition.products_ui import ProductsPage


def create_diary_page(context: AppContext):
    return DiaryPage(context)


def create_products_page(context: AppContext):
    return ProductsPage(context)

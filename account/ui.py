# Точки подключения страниц профиля к главному окну.
# Заглушки заменяются готовыми страницами без изменения сигнатур функций.

from common.context import AppContext
from common.pages import PlaceholderPage


def create_profile_page(context: AppContext):
    return PlaceholderPage(context, "Персональный профиль")

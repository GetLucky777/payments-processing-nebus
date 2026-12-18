from dishka import AsyncContainer, Provider, make_async_container

from src.settings import Settings


def make_container(*providers: Provider, settings: Settings) -> AsyncContainer:
    """Собирает контейнер зависимостей приложения.

    Args:
        *providers: Провайдеры зависимостей.
        settings: Настройки приложения.

    Returns:
        Контейнер зависимостей.
    """
    return make_async_container(*providers, context={Settings: settings})

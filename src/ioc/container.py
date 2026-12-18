from dishka import AsyncContainer, Provider, make_async_container

from src.infrastructure.config import Settings
from src.ioc.settings import SettingsProvider
from src.ioc.use_cases import UseCasesProvider


def make_container(*providers: Provider, settings: Settings) -> AsyncContainer:
    """Собирает контейнер зависимостей приложения.

    Args:
        *providers: Провайдеры хранилищ, например подключения к PostgreSQL.
        settings: Настройки приложения.

    Returns:
        Контейнер зависимостей.
    """
    return make_async_container(
        SettingsProvider(),
        UseCasesProvider(),
        *providers,
        context={Settings: settings},
    )

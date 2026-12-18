from typing import Any

from dishka import AsyncContainer, Provider, make_async_container
from faststream.rabbit import RabbitBroker

from src.settings import Settings


def make_container(
    *providers: Provider, settings: Settings, broker: RabbitBroker | None = None
) -> AsyncContainer:
    """Собирает контейнер зависимостей приложения.

    Args:
        *providers: Провайдеры зависимостей.
        settings: Настройки приложения.
        broker: Брокер FastStream, если он нужен приложению.

    Returns:
        Контейнер зависимостей.
    """
    context: dict[Any, Any] = {Settings: settings}
    if broker is not None:
        context[RabbitBroker] = broker
    return make_async_container(*providers, context=context)

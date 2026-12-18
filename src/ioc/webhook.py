from collections.abc import AsyncIterator

import aiohttp
from dishka import Provider, Scope, provide

from src.application.webhook import WebhookSender
from src.infrastructure.webhook import AiohttpWebhookSender
from src.settings import WebhookSettings


class WebhookProvider(Provider):
    """Провайдер отправки webhook-уведомлений."""

    @provide(scope=Scope.APP)
    async def client_session(
        self, settings: WebhookSettings
    ) -> AsyncIterator[aiohttp.ClientSession]:
        """Создаёт HTTP-клиент aiohttp.

        Args:
            settings: Настройки отправки webhook-уведомлений.

        Yields:
            HTTP-клиент aiohttp.
        """
        session = aiohttp.ClientSession(
            timeout=aiohttp.ClientTimeout(total=settings.timeout)
        )
        yield session
        await session.close()

    @provide(scope=Scope.APP)
    def webhook_sender(self, session: aiohttp.ClientSession) -> WebhookSender:
        """Создаёт отправителя webhook-уведомлений.

        Args:
            session: HTTP-клиент aiohttp.

        Returns:
            Отправитель webhook-уведомлений.
        """
        return AiohttpWebhookSender(session)

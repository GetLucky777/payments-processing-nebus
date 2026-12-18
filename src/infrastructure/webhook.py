from typing import Any

import aiohttp

from src.application.errors import WebhookError
from src.application.webhook import WebhookSender


class AiohttpWebhookSender(WebhookSender):
    """Отправитель webhook-уведомлений через aiohttp.

    Attributes:
        session: HTTP-клиент aiohttp.
    """

    def __init__(self, session: aiohttp.ClientSession) -> None:
        """Создаёт отправителя.

        Args:
            session: HTTP-клиент aiohttp.
        """
        self.session = session

    async def send(self, url: str, payload: dict[str, Any]) -> None:
        """Отправляет POST-запрос с JSON-телом на URL клиента.

        Args:
            url: URL для уведомления.
            payload: Тело уведомления.

        Raises:
            WebhookError: Если запрос не удался или клиент ответил не 2xx.
        """
        try:
            async with self.session.post(url, json=payload) as response:
                response.raise_for_status()
        except (aiohttp.ClientError, TimeoutError) as exc:
            raise WebhookError from exc

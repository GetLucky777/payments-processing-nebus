from typing import Any, Protocol


class WebhookSender(Protocol):
    """Отправитель webhook-уведомлений клиенту."""

    async def send(self, url: str, payload: dict[str, Any]) -> None:
        """Отправляет уведомление на URL клиента.

        Args:
            url: URL для уведомления.
            payload: Тело уведомления.

        Raises:
            WebhookError: Если клиент не принял уведомление.
        """
        ...

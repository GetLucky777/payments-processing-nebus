from typing import Any, Protocol


class MessagePublisher(Protocol):
    """Публикатор сообщений в брокер."""

    async def publish(self, queue_name: str, payload: dict[str, Any]) -> None:
        """Публикует сообщение в очередь.

        Args:
            queue_name: Очередь для публикации.
            payload: Тело сообщения.

        Raises:
            BrokerError: Если брокер не принял сообщение.
        """
        ...

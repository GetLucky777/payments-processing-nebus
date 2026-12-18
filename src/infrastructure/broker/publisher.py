from typing import Any

from aio_pika.exceptions import AMQPError
from faststream.rabbit import RabbitBroker

from src.application.errors import BrokerError
from src.application.publisher import MessagePublisher


class FastStreamMessagePublisher(MessagePublisher):
    """Публикатор сообщений в RabbitMQ через FastStream.

    Attributes:
        broker: Брокер FastStream.
    """

    def __init__(self, broker: RabbitBroker) -> None:
        """Инициализация публикатора.

        Args:
            broker: Брокер FastStream.
        """
        self.broker = broker

    async def publish(self, queue_name: str, payload: dict[str, Any]) -> None:
        """Публикует persistent-сообщение в очередь.

        Args:
            queue_name: Очередь для публикации.
            payload: Тело сообщения.

        Raises:
            BrokerError: Если брокер не принял сообщение.
        """
        try:
            await self.broker.publish(payload, queue=queue_name, persist=True)
        except (AMQPError, ConnectionError, TimeoutError) as exc:
            raise BrokerError from exc

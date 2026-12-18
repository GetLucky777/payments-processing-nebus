from dishka import Provider, Scope, from_context, provide
from faststream.rabbit import RabbitBroker

from src.application.publisher import MessagePublisher
from src.infrastructure.broker.publisher import FastStreamMessagePublisher


class BrokerProvider(Provider):
    """Провайдер подключения к RabbitMQ."""

    broker = from_context(provides=RabbitBroker, scope=Scope.APP)

    @provide(scope=Scope.APP)
    def message_publisher(self, broker: RabbitBroker) -> MessagePublisher:
        """Создаёт публикатор сообщений.

        Args:
            broker: Брокер FastStream.

        Returns:
            Публикатор сообщений.
        """
        return FastStreamMessagePublisher(broker)

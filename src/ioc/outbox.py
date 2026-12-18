from dishka import Provider, Scope, provide

from src.application.publisher import MessagePublisher
from src.application.uow import UnitOfWork
from src.application.use_cases.publish_outbox_messages import PublishOutboxMessages


class OutboxProvider(Provider):
    """Провайдер публикации outbox."""

    @provide(scope=Scope.REQUEST)
    def publish_outbox_messages(
        self, uow: UnitOfWork, publisher: MessagePublisher
    ) -> PublishOutboxMessages:
        """Создаёт use case публикации outbox.

        Args:
            uow: Unit of Work.
            publisher: Публикатор сообщений.

        Returns:
            Use case публикации outbox.
        """
        return PublishOutboxMessages(uow, publisher)

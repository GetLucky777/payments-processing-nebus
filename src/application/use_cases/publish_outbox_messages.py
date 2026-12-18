import uuid
from datetime import UTC, datetime

from src.application.errors import BrokerError
from src.application.publisher import MessagePublisher
from src.application.uow import UnitOfWork


class PublishOutboxMessages:
    """Публикация неопубликованных сообщений outbox в брокер.

    Attributes:
        uow: Unit of Work.
        publisher: Публикатор сообщений.
    """

    def __init__(self, uow: UnitOfWork, publisher: MessagePublisher) -> None:
        """Создаёт use case.

        Args:
            uow: Unit of Work.
            publisher: Публикатор сообщений.
        """
        self.uow = uow
        self.publisher = publisher

    async def execute(self, batch_size: int) -> int:
        """Публикует пачку сообщений и помечает их опубликованными.

        Если брокер не принял сообщение, уже отправленные сообщения пачки
        помечаются опубликованными, а остальные остаются до следующего вызова.

        Args:
            batch_size: Максимальное количество сообщений в пачке.

        Returns:
            Количество опубликованных сообщений.

        Raises:
            BrokerError: Если брокер не принял сообщение.
        """
        async with self.uow:
            messages = await self.uow.outbox.get_unpublished(batch_size)
            published: list[uuid.UUID] = []
            error: BrokerError | None = None
            for message in messages:
                try:
                    await self.publisher.publish(message.queue_name, message.payload)
                except BrokerError as exc:
                    error = exc
                    break
                published.append(message.ident)
            if published:
                await self.uow.outbox.mark_published(published, datetime.now(UTC))
                await self.uow.commit()
        if error is not None:
            raise error
        return len(published)

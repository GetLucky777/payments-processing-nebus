import asyncio
import logging
from contextlib import suppress

from dishka import AsyncContainer

from src.application.errors import BrokerError, DatabaseError
from src.application.use_cases.publish_outbox_messages import PublishOutboxMessages
from src.settings import OutboxSettings

logger = logging.getLogger(__name__)


class OutboxPublishingTask:
    """Фоновая задача публикации outbox.

    Attributes:
        container: Контейнер зависимостей.
        settings: Настройки публикации outbox.
    """

    def __init__(self, container: AsyncContainer, settings: OutboxSettings) -> None:
        """Создаёт задачу.

        Args:
            container: Контейнер зависимостей.
            settings: Настройки публикации outbox.
        """
        self.container = container
        self.settings = settings
        self._stopping = asyncio.Event()
        self._task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        """Запускает задачу в фоне."""
        self._stopping.clear()
        self._task = asyncio.create_task(self._run())

    async def stop(self) -> None:
        """Останавливает задачу, дожидаясь окончания текущей пачки."""
        self._stopping.set()
        if self._task is not None:
            await self._task
            self._task = None

    async def _run(self) -> None:
        """Публикует пачки, пока задачу не остановят."""
        while not self._stopping.is_set():
            published = await self._publish_batch()
            if published < self.settings.batch_size:
                with suppress(TimeoutError):
                    await asyncio.wait_for(
                        self._stopping.wait(), self.settings.poll_interval
                    )

    async def _publish_batch(self) -> int:
        """Публикует одну пачку.

        Returns:
            Количество опубликованных сообщений, 0 при ошибке.
        """
        try:
            async with self.container() as request:
                use_case = await request.get(PublishOutboxMessages)
                return await use_case.execute(self.settings.batch_size)
        except BrokerError, DatabaseError:
            logger.exception("Не удалось опубликовать сообщения outbox")
            return 0

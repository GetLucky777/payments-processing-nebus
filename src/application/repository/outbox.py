import uuid
from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from src.application.outbox import OutboxMessage


class OutboxRepository(Protocol):
    """Хранилище сообщений outbox."""

    async def add(self, message: OutboxMessage) -> None:
        """Добавляет новое сообщение.

        Args:
            message: Сообщение для сохранения.
        """
        ...

    async def get_unpublished(self, limit: int) -> list[OutboxMessage]:
        """Выбирает неопубликованные сообщения.

        Args:
            limit: Максимальное количество сообщений.

        Returns:
            Неопубликованные сообщения.
        """
        ...

    async def mark_published(self, idents: Sequence[uuid.UUID], now: datetime) -> None:
        """Помечает сообщения опубликованными.

        Args:
            idents: Идентификаторы опубликованных сообщений.
            now: Время даты публикации.
        """
        ...

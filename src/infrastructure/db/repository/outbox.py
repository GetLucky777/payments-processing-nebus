import uuid
from collections.abc import Sequence
from datetime import datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.outbox import OutboxMessage
from src.application.repository.outbox import OutboxRepository
from src.infrastructure.db.models import OutboxModel


class SqlAlchemyOutboxRepository(OutboxRepository):
    """Хранилище сообщений outbox в PostgreSQL на основе SQLAlchemy.

    Attributes:
        session: Сессия SQLAlchemy, в транзакции которой выполняются запросы.
    """

    def __init__(self, session: AsyncSession) -> None:
        """Создаёт репозиторий поверх сессии.

        Args:
            session: Сессия SQLAlchemy.
        """
        self.session = session

    async def add(self, message: OutboxMessage) -> None:
        """Добавляет новое сообщение в сессию.

        Args:
            message: Сообщение для сохранения.
        """
        self.session.add(
            OutboxModel(
                id=message.ident,
                queue_name=message.queue_name,
                payload=message.payload,
                created_at=message.created_at,
                published_at=message.published_at,
            )
        )

    async def get_unpublished(self, limit: int) -> list[OutboxMessage]:
        """Выбирает неопубликованные сообщения в порядке создания.

        Строки блокируются через ``FOR UPDATE SKIP LOCKED`` до конца транзакции

        Args:
            limit: Максимальное количество сообщений.

        Returns:
            Неопубликованные сообщения, старые первыми.
        """
        models = await self.session.scalars(
            select(OutboxModel)
            .where(OutboxModel.published_at.is_(None))
            .order_by(OutboxModel.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
        return [
            OutboxMessage(
                ident=model.id,
                queue_name=model.queue_name,
                payload=model.payload,
                created_at=model.created_at,
                published_at=model.published_at,
            )
            for model in models
        ]

    async def mark_published(self, idents: Sequence[uuid.UUID], now: datetime) -> None:
        """Помечает сообщения опубликованными.

        Args:
            idents: Идентификаторы опубликованных сообщений.
            now: Время даты публикации.
        """
        await self.session.execute(
            update(OutboxModel)
            .where(OutboxModel.id.in_(idents))
            .values(published_at=now)
        )

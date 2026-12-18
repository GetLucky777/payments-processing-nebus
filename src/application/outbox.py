import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Self


@dataclass
class OutboxMessage:
    """Сообщение, ожидающее публикации в брокер.

    Attributes:
        ident: Идентификатор сообщения.
        queue_name: Очередь для публикации.
        payload: Тело сообщения.
        created_at: Дата создания сообщения.
        published_at: Дата публикации в брокер, ``None`` пока не опубликовано.
    """

    ident: uuid.UUID
    queue_name: str
    payload: dict[str, Any]
    created_at: datetime
    published_at: datetime | None = None

    @classmethod
    def create(cls, *, queue_name: str, payload: dict[str, Any], now: datetime) -> Self:
        """Создаёт новое неопубликованное сообщение.

        Args:
            queue_name: Очередь для публикации.
            payload: Тело сообщения.
            now: Текущее время, становится датой создания сообщения.

        Returns:
            Новое сообщение с идентификатором UUIDv7.
        """
        return cls(
            ident=uuid.uuid7(),
            queue_name=queue_name,
            payload=payload,
            created_at=now,
        )

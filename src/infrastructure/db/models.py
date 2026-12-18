import uuid
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Any

from sqlalchemy import DateTime, Index, MetaData, Numeric, String, Text, Uuid
from sqlalchemy.dialects.postgresql import ENUM, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

from src.domain.enums import Currency, PaymentStatus

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


class Base(DeclarativeBase):
    """Базовый класс ORM-моделей.

    Attributes:
        metadata: Метаданные схемы с правилами именования индексов и ограничений.
    """

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def _enum_values(enum_cls: type[StrEnum]) -> list[str]:
    """Возвращает значения enum для хранения в БД.

    Args:
        enum_cls: Класс enum.

    Returns:
        Значения членов enum, например ``["pending", "succeeded", "failed"]``.
    """
    return [member.value for member in enum_cls]


class PaymentModel(Base):
    """ORM-модель таблицы ``payments``.

    Attributes:
        id: Идентификатор платежа.
        amount: Сумма платежа.
        currency: Валюта платежа.
        description: Описание платежа.
        metadata_: Дополнительные данные клиента, колонка ``metadata``.
        status: Статус платежа.
        idempotency_key: Ключ идемпотентности, уникальный.
        webhook_url: URL для уведомления о результате обработки.
        created_at: Дата создания платежа.
        processed_at: Дата обработки платежа.
    """

    __tablename__ = "payments"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, comment="Идентификатор платежа"
    )
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), comment="Сумма платежа")
    currency: Mapped[Currency] = mapped_column(
        ENUM(Currency, name="currency", values_callable=_enum_values),
        comment="Валюта платежа",
    )
    description: Mapped[str] = mapped_column(Text, comment="Описание платежа")
    metadata_: Mapped[dict[str, Any]] = mapped_column(
        "metadata", JSONB, comment="Дополнительные данные клиента"
    )
    status: Mapped[PaymentStatus] = mapped_column(
        ENUM(PaymentStatus, name="payment_status", values_callable=_enum_values),
        comment="Статус платежа",
    )
    idempotency_key: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        comment="Ключ идемпотентности из заголовка Idempotency-Key",
    )
    webhook_url: Mapped[str] = mapped_column(
        Text, comment="URL для уведомления о результате обработки"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), comment="Дата создания платежа"
    )
    processed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="Дата обработки платежа"
    )


class OutboxModel(Base):
    """ORM-модель таблицы ``outbox`` для паттерна Transactional Outbox.

    Attributes:
        id: Идентификатор сообщения.
        queue_name: Очередь для публикации.
        payload: Тело сообщения.
        created_at: Дата создания сообщения.
        published_at: Дата публикации в брокер, ``None`` пока не опубликовано.
    """

    __tablename__ = "outbox"

    id: Mapped[uuid.UUID] = mapped_column(
        Uuid, primary_key=True, comment="Идентификатор сообщения"
    )
    queue_name: Mapped[str] = mapped_column(
        String(255), comment="Очередь для публикации"
    )
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB, comment="Тело сообщения")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), comment="Дата создания сообщения"
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), comment="Дата публикации в брокер"
    )

    __table_args__ = (
        Index(
            "ix_outbox_unpublished",
            "created_at",
            postgresql_where=published_at.is_(None),
        ),
    )

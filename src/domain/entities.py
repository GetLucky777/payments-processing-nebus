import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Self

from src.domain.enums import PaymentStatus
from src.domain.errors import InvalidStatusTransitionError
from src.domain.value_objects import Money


@dataclass(eq=False)
class Payment:
    """Платёж, принятый на обработку.

    Платёж создаётся в статусе ``pending`` и один раз переводится в финальный
    статус ``succeeded`` или ``failed``. Платежи равны, если совпадают их ``id``.

    Attributes:
        id: Уникальный идентификатор платежа.
        money: Сумма и валюта платежа.
        description: Описание платежа.
        metadata: Дополнительные данные клиента.
        idempotency_key: Ключ для защиты от повторного создания платежа.
        webhook_url: URL для уведомления о результате обработки.
        status: Текущий статус платежа.
        created_at: Дата создания платежа.
        processed_at: Дата обработки платежа, ``None`` пока платёж не обработан.
    """

    id: uuid.UUID
    money: Money
    description: str
    metadata: dict[str, Any]
    idempotency_key: str
    webhook_url: str
    status: PaymentStatus
    created_at: datetime
    processed_at: datetime | None = None

    @classmethod
    def create(
        cls,
        *,
        money: Money,
        description: str,
        metadata: dict[str, Any],
        idempotency_key: str,
        webhook_url: str,
        now: datetime,
    ) -> Self:
        """Создаёт новый платёж в статусе ``pending``.

        Args:
            money: Сумма и валюта платежа.
            description: Описание платежа.
            metadata: Дополнительные данные клиента.
            idempotency_key: Ключ для защиты от повторного создания платежа.
            webhook_url: URL для уведомления о результате обработки.
            now: Текущее время, становится датой создания платежа.

        Returns:
            Новый платёж с идентификатором UUIDv7.
        """
        return cls(
            id=uuid.uuid7(),
            money=money,
            description=description,
            metadata=metadata,
            idempotency_key=idempotency_key,
            webhook_url=webhook_url,
            status=PaymentStatus.PENDING,
            created_at=now,
        )

    def mark_succeeded(self, now: datetime) -> None:
        """Переводит платёж в статус ``succeeded``.

        Args:
            now: Текущее время, становится датой обработки платежа.

        Raises:
            InvalidStatusTransitionError: Если платёж уже не в статусе ``pending``.
        """
        self._finish(PaymentStatus.SUCCEEDED, now)

    def mark_failed(self, now: datetime) -> None:
        """Переводит платёж в статус ``failed``.

        Args:
            now: Текущее время, становится датой обработки платежа.

        Raises:
            InvalidStatusTransitionError: Если платёж уже не в статусе ``pending``.
        """
        self._finish(PaymentStatus.FAILED, now)

    def _finish(self, status: PaymentStatus, now: datetime) -> None:
        """Переводит платёж из ``pending`` в финальный статус.

        Args:
            status: Финальный статус платежа.
            now: Текущее время, становится датой обработки платежа.

        Raises:
            InvalidStatusTransitionError: Если платёж уже не в статусе ``pending``.
        """
        if self.status is not PaymentStatus.PENDING:
            raise InvalidStatusTransitionError(
                f"Cannot change status from {self.status} to {status}"
            )
        self.status = status
        self.processed_at = now

    def __eq__(self, other: object) -> bool:
        """Сравнивает платежи по идентификатору.

        Args:
            other: Объект для сравнения.

        Returns:
            ``True``, если ``other`` — платёж с тем же ``id``.
        """
        return isinstance(other, Payment) and other.id == self.id

    def __hash__(self) -> int:
        """Вычисляет хеш платежа по идентификатору.

        Returns:
            Хеш ``id`` платежа.
        """
        return hash(self.id)

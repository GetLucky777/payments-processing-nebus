import uuid
from typing import Protocol

from src.domain.entities import Payment


class PaymentRepository(Protocol):
    """Хранилище платежей."""

    async def add(self, payment: Payment) -> None:
        """Добавляет новый платёж.

        Args:
            payment: Платёж для сохранения.
        """
        ...

    async def update(self, payment: Payment) -> None:
        """Сохраняет изменения существующего платежа.

        Args:
            payment: Платёж с изменёнными данными.
        """
        ...

    async def get_by_ident(self, ident: uuid.UUID) -> Payment | None:
        """Ищет платёж по идентификатору.

        Args:
            ident: Идентификатор платежа.

        Returns:
            Найденный платёж или ``None``, если его нет.
        """
        ...

    async def get_by_ident_for_update(self, ident: uuid.UUID) -> Payment | None:
        """Ищет платёж по идентификатору и блокирует его до конца транзакции.

        Args:
            ident: Идентификатор платежа.

        Returns:
            Найденный платёж или ``None``, если его нет.
        """
        ...

    async def get_by_idempotency_key(self, idempotency_key: str) -> Payment | None:
        """Ищет платёж по ключу идемпотентности.

        Args:
            idempotency_key: Ключ идемпотентности из заголовка ``Idempotency-Key``.

        Returns:
            Найденный платёж или ``None``, если его нет.
        """
        ...

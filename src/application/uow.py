from types import TracebackType
from typing import Protocol, Self

from src.application.repository.outbox import OutboxRepository
from src.application.repository.payment import PaymentRepository


class UnitOfWork(Protocol):
    """Транзакция над хранилищами приложения.

    Attributes:
        payments: Хранилище платежей.
        outbox: Хранилище сообщений outbox.
    """

    payments: PaymentRepository
    outbox: OutboxRepository

    async def __aenter__(self) -> Self:
        """Начинает транзакцию.

        Returns:
            Этот же Unit of Work.
        """
        ...

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """Завершает транзакцию, откатывая незафиксированные изменения.

        Args:
            exc_type: Тип исключения, если блок завершился с ошибкой.
            exc_value: Исключение, если блок завершился с ошибкой.
            traceback: Трассировка исключения.

        Raises:
            DatabaseError: Если блок завершился ошибкой базы данных.
        """
        ...

    async def commit(self) -> None:
        """Фиксирует изменения.

        Raises:
            PaymentAlreadyExistsError: Если платёж с таким ключом идемпотентности
                уже существует.
            DatabaseError: Если не удалось зафиксировать изменения.
        """
        ...

    async def rollback(self) -> None:
        """Откатывает изменения."""
        ...

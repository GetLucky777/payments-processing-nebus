from types import TracebackType
from typing import Self

from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.errors import DatabaseError, PaymentAlreadyExistsError
from src.application.uow import UnitOfWork
from src.infrastructure.db.repository.outbox import SqlAlchemyOutboxRepository
from src.infrastructure.db.repository.payment import SqlAlchemyPaymentRepository

IDEMPOTENCY_KEY_CONSTRAINT = "uq_payments_idempotency_key"


class SqlAlchemyUnitOfWork(UnitOfWork):
    """Транзакция над хранилищами в PostgreSQL на основе сессии SQLAlchemy.

    Attributes:
        session: Сессия SQLAlchemy.
        payments: Хранилище платежей.
        outbox: Хранилище сообщений outbox.
    """

    def __init__(self, session: AsyncSession) -> None:
        """Создаёт Unit of Work поверх сессии.

        Args:
            session: Сессия SQLAlchemy.
        """
        self.session = session
        self.payments = SqlAlchemyPaymentRepository(session)
        self.outbox = SqlAlchemyOutboxRepository(session)

    async def __aenter__(self) -> Self:
        """Начинает транзакцию.

        Returns:
            Этот же Unit of Work.
        """
        return self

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
            DatabaseError: Если блок завершился ошибкой SQLAlchemy.
        """
        await self.rollback()
        if isinstance(exc_value, SQLAlchemyError):
            raise DatabaseError from exc_value

    async def commit(self) -> None:
        """Фиксирует изменения.

        Raises:
            PaymentAlreadyExistsError: Если платёж с таким ключом идемпотентности
                уже существует.
            DatabaseError: Если не удалось зафиксировать изменения.
        """
        try:
            await self.session.commit()
        except IntegrityError as exc:
            await self.rollback()
            driver_exception = getattr(exc.orig, "driver_exception", None)
            constraint_name = getattr(driver_exception, "constraint_name", None)
            if constraint_name == IDEMPOTENCY_KEY_CONSTRAINT:
                raise PaymentAlreadyExistsError from exc
            raise DatabaseError from exc
        except SQLAlchemyError as exc:
            await self.rollback()
            raise DatabaseError from exc

    async def rollback(self) -> None:
        """Откатывает изменения.

        Raises:
            DatabaseError: Если не удалось откатить изменения.
        """
        try:
            await self.session.rollback()
        except SQLAlchemyError as exc:
            raise DatabaseError from exc

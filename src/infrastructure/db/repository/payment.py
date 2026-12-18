import uuid

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.repository.payment import PaymentRepository
from src.domain.entities import Payment
from src.domain.value_objects import Money
from src.infrastructure.db.models import PaymentModel


class SqlAlchemyPaymentRepository(PaymentRepository):
    """Хранилище платежей в PostgreSQL на основе SQLAlchemy.

    Attributes:
        session: Сессия SQLAlchemy, в транзакции которой выполняются запросы.
    """

    def __init__(self, session: AsyncSession) -> None:
        """Создаёт репозиторий поверх сессии.

        Args:
            session: Сессия SQLAlchemy.
        """
        self.session = session

    async def add(self, payment: Payment) -> None:
        """Добавляет новый платёж в сессию.

        Args:
            payment: Платёж для сохранения.
        """
        self.session.add(
            PaymentModel(
                id=payment.id,
                amount=payment.money.amount,
                currency=payment.money.currency,
                description=payment.description,
                metadata_=payment.metadata,
                status=payment.status,
                idempotency_key=payment.idempotency_key,
                webhook_url=payment.webhook_url,
                created_at=payment.created_at,
                processed_at=payment.processed_at,
            )
        )

    async def update(self, payment: Payment) -> None:
        """Сохраняет изменения существующего платежа.

        Args:
            payment: Платёж с изменёнными данными.
        """
        await self.session.execute(
            update(PaymentModel)
            .where(PaymentModel.id == payment.id)
            .values(
                amount=payment.money.amount,
                currency=payment.money.currency,
                description=payment.description,
                metadata_=payment.metadata,
                status=payment.status,
                idempotency_key=payment.idempotency_key,
                webhook_url=payment.webhook_url,
                created_at=payment.created_at,
                processed_at=payment.processed_at,
            )
        )

    async def get_by_ident(self, ident: uuid.UUID) -> Payment | None:
        """Ищет платёж по идентификатору.

        Args:
            ident: Идентификатор платежа.

        Returns:
            Найденный платёж или ``None``, если его нет.
        """
        model = await self.session.get(PaymentModel, ident)
        if model is None:
            return None
        return Payment(
            id=model.id,
            money=Money(amount=model.amount, currency=model.currency),
            description=model.description,
            metadata=model.metadata_,
            idempotency_key=model.idempotency_key,
            webhook_url=model.webhook_url,
            status=model.status,
            created_at=model.created_at,
            processed_at=model.processed_at,
        )

    async def get_by_ident_for_update(self, ident: uuid.UUID) -> Payment | None:
        """Ищет платёж по идентификатору и блокирует его до конца транзакции.

        Строка блокируется через SELECT ... FOR UPDATE.

        Args:
            ident: Идентификатор платежа.

        Returns:
            Найденный платёж или ``None``, если его нет.
        """
        model = await self.session.get(
            PaymentModel, ident, with_for_update=True, populate_existing=True
        )
        if model is None:
            return None
        return Payment(
            id=model.id,
            money=Money(amount=model.amount, currency=model.currency),
            description=model.description,
            metadata=model.metadata_,
            idempotency_key=model.idempotency_key,
            webhook_url=model.webhook_url,
            status=model.status,
            created_at=model.created_at,
            processed_at=model.processed_at,
        )

    async def get_by_idempotency_key(self, idempotency_key: str) -> Payment | None:
        """Ищет платёж по ключу идемпотентности.

        Args:
            idempotency_key: Ключ идемпотентности из заголовка ``Idempotency-Key``.

        Returns:
            Найденный платёж или ``None``, если его нет.
        """
        model = await self.session.scalar(
            select(PaymentModel).where(PaymentModel.idempotency_key == idempotency_key)
        )
        if model is None:
            return None
        return Payment(
            id=model.id,
            money=Money(amount=model.amount, currency=model.currency),
            description=model.description,
            metadata=model.metadata_,
            idempotency_key=model.idempotency_key,
            webhook_url=model.webhook_url,
            status=model.status,
            created_at=model.created_at,
            processed_at=model.processed_at,
        )

from datetime import UTC, datetime

from src.application.dto import CreatePaymentDTO
from src.application.errors import PaymentAlreadyExistsError
from src.application.outbox import OutboxMessage
from src.application.uow import UnitOfWork
from src.domain.entities import Payment


class CreatePayment:
    """Создание платежа с публикацией события через outbox.

    Attributes:
        uow: Unit of Work.
        queue_name: Очередь для события о новом платеже.
    """

    def __init__(self, uow: UnitOfWork, queue_name: str) -> None:
        """Создаёт use case.

        Args:
            uow: Unit of Work.
            queue_name: Очередь для события о новом платеже.
        """
        self.uow = uow
        self.queue_name = queue_name

    async def execute(self, dto: CreatePaymentDTO) -> Payment:
        """Создаёт платёж или возвращает уже созданный с тем же ключом.

        Args:
            dto: Данные для создания платежа.

        Returns:
            Новый платёж или существующий с тем же ключом идемпотентности.
        """
        async with self.uow:
            existing = await self.uow.payments.get_by_idempotency_key(
                dto.idempotency_key
            )
            if existing is not None:
                return existing

            now = datetime.now(UTC)
            payment = Payment.create(
                money=dto.money,
                description=dto.description,
                metadata=dto.metadata,
                idempotency_key=dto.idempotency_key,
                webhook_url=dto.webhook_url,
                now=now,
            )
            await self.uow.payments.add(payment)
            await self.uow.outbox.add(
                OutboxMessage.create(
                    queue_name=self.queue_name,
                    payload={"payment_id": str(payment.id)},
                    now=now,
                )
            )

            try:
                await self.uow.commit()
            except PaymentAlreadyExistsError:
                # Может быть гонка, защищаемся от нее unique constraint в БД
                existing = await self.uow.payments.get_by_idempotency_key(
                    dto.idempotency_key
                )
                if existing is None:
                    raise
                return existing

            return payment

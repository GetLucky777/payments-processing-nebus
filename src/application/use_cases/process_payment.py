import uuid
from datetime import UTC, datetime

from src.application.errors import PaymentNotFoundError
from src.application.gateway import PaymentGateway
from src.application.uow import UnitOfWork
from src.domain.entities import Payment
from src.domain.enums import PaymentStatus


class ProcessPayment:
    """Обработка платежа через платёжный шлюз.

    Attributes:
        uow: Unit of Work.
        gateway: Платёжный шлюз.
    """

    def __init__(self, uow: UnitOfWork, gateway: PaymentGateway) -> None:
        """Создаёт use case.

        Args:
            uow: Unit of Work.
            gateway: Платёжный шлюз.
        """
        self.uow = uow
        self.gateway = gateway

    async def execute(self, payment_id: uuid.UUID) -> Payment | None:
        """Проводит платёж через шлюз и сохраняет итоговый статус.

        Шлюз вызывается вне транзакции. Итоговый статус записывается под
        блокировкой строки и только если платёж всё ещё ``pending``.

        Args:
            payment_id: Идентификатор платежа.

        Returns:
            Обработанный платёж или ``None``, если его уже обработали.

        Raises:
            PaymentNotFoundError: Если платежа с таким идентификатором нет.
        """
        async with self.uow:
            payment = await self.uow.payments.get_by_ident(payment_id)
        if payment is None:
            raise PaymentNotFoundError
        if payment.status is not PaymentStatus.PENDING:
            return None

        succeeded = await self.gateway.charge(payment)

        async with self.uow:
            payment = await self.uow.payments.get_by_ident_for_update(payment_id)
            if payment is None:
                raise PaymentNotFoundError
            if payment.status is not PaymentStatus.PENDING:
                return None
            now = datetime.now(UTC)
            if succeeded:
                payment.mark_succeeded(now)
            else:
                payment.mark_failed(now)
            await self.uow.payments.update(payment)
            await self.uow.commit()
        return payment

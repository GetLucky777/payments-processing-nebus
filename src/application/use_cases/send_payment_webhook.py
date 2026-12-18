import uuid

from src.application.errors import PaymentNotFoundError
from src.application.uow import UnitOfWork
from src.application.webhook import WebhookSender
from src.domain.enums import PaymentStatus


class SendPaymentWebhook:
    """Уведомление клиента о результате обработки платежа.

    Attributes:
        uow: Unit of Work.
        sender: Отправитель webhook-уведомлений.
    """

    def __init__(self, uow: UnitOfWork, sender: WebhookSender) -> None:
        """Создаёт use case.

        Args:
            uow: Unit of Work.
            sender: Отправитель webhook-уведомлений.
        """
        self.uow = uow
        self.sender = sender

    async def execute(self, payment_id: uuid.UUID) -> bool:
        """Отправляет webhook, если платёж в итоговом статусе.

        Args:
            payment_id: Идентификатор платежа.

        Returns:
            ``True``, если уведомление отправлено, ``False``, если платёж ещё
            не обработан.

        Raises:
            PaymentNotFoundError: Если платежа с таким идентификатором нет.
            WebhookError: Если клиент не принял уведомление.
        """
        async with self.uow:
            payment = await self.uow.payments.get_by_ident(payment_id)
        if payment is None:
            raise PaymentNotFoundError
        if payment.status is PaymentStatus.PENDING or payment.processed_at is None:
            return False
        await self.sender.send(
            payment.webhook_url,
            {
                "payment_id": str(payment.id),
                "status": payment.status.value,
                "amount": str(payment.money.amount),
                "currency": payment.money.currency.value,
                "processed_at": payment.processed_at.isoformat(),
            },
        )
        return True

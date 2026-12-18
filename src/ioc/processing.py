from dishka import Provider, Scope, provide

from src.application.gateway import PaymentGateway
from src.application.uow import UnitOfWork
from src.application.use_cases.process_payment import ProcessPayment
from src.application.use_cases.send_payment_webhook import SendPaymentWebhook
from src.application.webhook import WebhookSender


class ProcessingProvider(Provider):
    """Провайдер обработки платежей."""

    @provide(scope=Scope.REQUEST)
    def process_payment(
        self, uow: UnitOfWork, gateway: PaymentGateway
    ) -> ProcessPayment:
        """Создаёт use case обработки платежа.

        Args:
            uow: Unit of Work.
            gateway: Платёжный шлюз.

        Returns:
            Use case обработки платежа.
        """
        return ProcessPayment(uow, gateway)

    @provide(scope=Scope.REQUEST)
    def send_payment_webhook(
        self, uow: UnitOfWork, sender: WebhookSender
    ) -> SendPaymentWebhook:
        """Создаёт use case отправки webhook.

        Args:
            uow: Unit of Work.
            sender: Отправитель webhook-уведомлений.

        Returns:
            Use case отправки webhook.
        """
        return SendPaymentWebhook(uow, sender)

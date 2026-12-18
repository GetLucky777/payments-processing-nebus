from dishka import Provider, Scope, provide

from src.application.gateway import PaymentGateway
from src.application.uow import UnitOfWork
from src.application.use_cases.process_payment import ProcessPayment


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

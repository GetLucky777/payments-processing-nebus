from dishka import Provider, Scope, provide

from src.application.uow import UnitOfWork
from src.application.use_cases.create_payment import CreatePayment
from src.application.use_cases.get_payment import GetPayment
from src.infrastructure.config import BrokerSettings


class UseCasesProvider(Provider):
    """Провайдер use case'ов."""

    @provide(scope=Scope.REQUEST)
    def create_payment(
        self, uow: UnitOfWork, broker_settings: BrokerSettings
    ) -> CreatePayment:
        """Создаёт use case создания платежа.

        Args:
            uow: Unit of Work.
            broker_settings: Настройки RabbitMQ.

        Returns:
            Use case создания платежа.
        """
        return CreatePayment(uow, broker_settings.payments_new_queue)

    @provide(scope=Scope.REQUEST)
    def get_payment(self, uow: UnitOfWork) -> GetPayment:
        """Создаёт use case получения платежа.

        Args:
            uow: Unit of Work.

        Returns:
            Use case получения платежа.
        """
        return GetPayment(uow)

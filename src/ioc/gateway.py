from dishka import Provider, Scope, provide

from src.application.gateway import PaymentGateway
from src.infrastructure.gateway import EmulatedPaymentGateway


class GatewayProvider(Provider):
    """Провайдер платёжного шлюза."""

    @provide(scope=Scope.APP)
    def payment_gateway(self) -> PaymentGateway:
        """Создаёт эмулятор платёжного шлюза.

        Returns:
            Платёжный шлюз.
        """
        return EmulatedPaymentGateway()

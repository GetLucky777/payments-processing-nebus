from typing import Protocol

from src.domain.entities import Payment


class PaymentGateway(Protocol):
    """Внешний платёжный шлюз."""

    async def charge(self, payment: Payment) -> bool:
        """Проводит платёж через шлюз.

        Args:
            payment: Платёж для проведения.

        Returns:
            ``True``, если шлюз провёл платёж, ``False``, если отклонил.
        """
        ...

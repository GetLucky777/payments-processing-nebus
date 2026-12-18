import asyncio
import random

from src.application.gateway import PaymentGateway
from src.domain.entities import Payment


class EmulatedPaymentGateway(PaymentGateway):
    """Эмулятор платёжного шлюза со случайной задержкой и результатом.

    Attributes:
        min_delay: Минимальная задержка обработки в секундах.
        max_delay: Максимальная задержка обработки в секундах.
        success_rate: Вероятность успешного проведения платежа.
        rng: Генератор случайных чисел.
    """

    def __init__(
        self,
        min_delay: float = 2.0,
        max_delay: float = 5.0,
        success_rate: float = 0.9,
        rng: random.Random | None = None,
    ) -> None:
        """Создаёт эмулятор.

        Args:
            min_delay: Минимальная задержка обработки в секундах.
            max_delay: Максимальная задержка обработки в секундах.
            success_rate: Вероятность успешного проведения платежа.
            rng: Генератор случайных чисел, по умолчанию новый.
        """
        self.min_delay = min_delay
        self.max_delay = max_delay
        self.success_rate = success_rate
        self.rng = rng or random.Random()

    async def charge(self, payment: Payment) -> bool:
        """Эмулирует проведение платежа.

        Args:
            payment: Платёж для проведения.

        Returns:
            ``True`` с вероятностью ``success_rate``, иначе ``False``.
        """
        await asyncio.sleep(self.rng.uniform(self.min_delay, self.max_delay))
        return self.rng.random() < self.success_rate

import uuid

from src.application.errors import PaymentNotFoundError
from src.application.uow import UnitOfWork
from src.domain.entities import Payment


class GetPayment:
    """Получение платежа по идентификатору.

    Attributes:
        uow: Unit of Work.
    """

    def __init__(self, uow: UnitOfWork) -> None:
        """Создаёт use case.

        Args:
            uow: Unit of Work.
        """
        self.uow = uow

    async def execute(self, payment_id: uuid.UUID) -> Payment:
        """Возвращает платёж по идентификатору.

        Args:
            payment_id: Идентификатор платежа.

        Returns:
            Найденный платёж.

        Raises:
            PaymentNotFoundError: Если платежа с таким идентификатором нет.
        """
        async with self.uow:
            payment = await self.uow.payments.get_by_ident(payment_id)
        if payment is None:
            raise PaymentNotFoundError
        return payment

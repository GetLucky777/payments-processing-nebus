import uuid

import pytest
from dishka import AsyncContainer

from src.application.errors import PaymentNotFoundError
from src.application.repository.payment import PaymentRepository
from src.application.use_cases.get_payment import GetPayment
from src.domain.entities import Payment
from tests.factories import PaymentFactory
from tests.unit.fakes import FakePaymentRepository


async def _get(container: AsyncContainer, payment_id: uuid.UUID) -> Payment:
    async with container() as request:
        use_case = await request.get(GetPayment)
        return await use_case.execute(payment_id)


async def test_returns_payment(container: AsyncContainer) -> None:
    payments = await container.get(PaymentRepository)
    assert isinstance(payments, FakePaymentRepository)
    payment = PaymentFactory.build()
    payments.committed[payment.id] = payment

    found = await _get(container, payment.id)

    assert found == payment


async def test_raises_not_found_for_unknown_payment(container: AsyncContainer) -> None:
    payments = await container.get(PaymentRepository)
    assert isinstance(payments, FakePaymentRepository)
    payment = PaymentFactory.build()
    payments.committed[payment.id] = payment

    with pytest.raises(PaymentNotFoundError):
        await _get(container, PaymentFactory.build().id)

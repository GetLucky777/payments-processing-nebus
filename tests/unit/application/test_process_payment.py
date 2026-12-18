import uuid
from dataclasses import replace
from datetime import UTC, datetime

import pytest
from dishka import AsyncContainer

from src.application.errors import PaymentNotFoundError
from src.application.gateway import PaymentGateway
from src.application.repository.payment import PaymentRepository
from src.application.uow import UnitOfWork
from src.application.use_cases.process_payment import ProcessPayment
from src.domain.entities import Payment
from src.domain.enums import PaymentStatus
from tests.factories import PaymentFactory
from tests.unit.fakes import FakePaymentGateway, FakePaymentRepository, FakeUnitOfWork


async def _payments(container: AsyncContainer) -> FakePaymentRepository:
    payments = await container.get(PaymentRepository)
    assert isinstance(payments, FakePaymentRepository)
    return payments


async def _gateway(container: AsyncContainer) -> FakePaymentGateway:
    gateway = await container.get(PaymentGateway)
    assert isinstance(gateway, FakePaymentGateway)
    return gateway


async def _save(container: AsyncContainer, payment: Payment) -> None:
    payments = await _payments(container)
    payments.committed[payment.id] = payment


async def _process(container: AsyncContainer, payment_id: uuid.UUID) -> Payment | None:
    async with container() as request:
        use_case = await request.get(ProcessPayment)
        return await use_case.execute(payment_id)


@pytest.mark.parametrize(
    ("succeeds", "status"),
    [(True, PaymentStatus.SUCCEEDED), (False, PaymentStatus.FAILED)],
)
async def test_saves_gateway_result(
    container: AsyncContainer, succeeds: bool, status: PaymentStatus
) -> None:
    payment = PaymentFactory.build()
    await _save(container, payment)
    gateway = await _gateway(container)
    gateway.succeeds = succeeds
    before = datetime.now(UTC)

    processed = await _process(container, payment.id)

    stored = (await _payments(container)).committed[payment.id]
    assert processed is not None
    assert processed.status is status
    assert stored.status is status
    assert stored.processed_at is not None
    assert before <= stored.processed_at <= datetime.now(UTC)
    assert gateway.charged == [payment]


@pytest.mark.parametrize("status", [PaymentStatus.SUCCEEDED, PaymentStatus.FAILED])
async def test_skips_already_processed_payment(
    container: AsyncContainer, status: PaymentStatus
) -> None:
    processed_at = datetime(2026, 1, 1, tzinfo=UTC)
    payment = PaymentFactory.build(status=status, processed_at=processed_at)
    await _save(container, payment)

    processed = await _process(container, payment.id)

    stored = (await _payments(container)).committed[payment.id]
    assert processed is None
    assert stored.status is status
    assert stored.processed_at == processed_at
    assert (await _gateway(container)).charged == []


async def test_raises_not_found_for_unknown_payment(
    container: AsyncContainer,
) -> None:
    with pytest.raises(PaymentNotFoundError):
        await _process(container, PaymentFactory.build().id)

    assert (await _gateway(container)).charged == []


async def test_does_not_overwrite_result_of_concurrent_processing(
    container: AsyncContainer,
) -> None:
    payment = PaymentFactory.build()
    await _save(container, payment)
    payments = await _payments(container)
    gateway = await _gateway(container)
    gateway.succeeds = False
    concurrent = replace(
        payment,
        status=PaymentStatus.SUCCEEDED,
        processed_at=datetime(2026, 1, 1, tzinfo=UTC),
    )

    def _finish_concurrently() -> None:
        payments.committed[payment.id] = concurrent

    gateway.on_charge = _finish_concurrently

    processed = await _process(container, payment.id)

    stored = payments.committed[payment.id]
    assert processed is None
    assert stored.status is PaymentStatus.SUCCEEDED
    assert stored.processed_at == concurrent.processed_at


async def test_calls_gateway_outside_transaction(
    container: AsyncContainer,
) -> None:
    payment = PaymentFactory.build()
    await _save(container, payment)
    gateway = await _gateway(container)
    in_transaction: list[bool] = []

    async with container() as request:
        uow = await request.get(UnitOfWork)
        assert isinstance(uow, FakeUnitOfWork)
        gateway.on_charge = lambda: in_transaction.append(uow.in_transaction)
        use_case = await request.get(ProcessPayment)
        await use_case.execute(payment.id)

    assert in_transaction == [False]

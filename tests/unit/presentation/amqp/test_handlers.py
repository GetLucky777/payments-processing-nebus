from collections.abc import AsyncIterator
from datetime import UTC, datetime

import pytest
from dishka import AsyncContainer
from faststream.rabbit import RabbitBroker, TestRabbitBroker
from pydantic import ValidationError

from src.application.errors import PaymentNotFoundError
from src.application.gateway import PaymentGateway
from src.application.repository.payment import PaymentRepository
from src.consumer import create_broker, create_consumer_app
from src.domain.entities import Payment
from src.domain.enums import PaymentStatus
from src.settings import Settings
from tests.factories import PaymentFactory
from tests.unit.fakes import FakePaymentGateway, FakePaymentRepository


@pytest.fixture
async def broker(
    container: AsyncContainer, settings: Settings
) -> AsyncIterator[RabbitBroker]:
    broker = create_broker(settings.broker)
    create_consumer_app(container, broker, settings)
    async with TestRabbitBroker(broker) as test_broker:
        yield test_broker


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


@pytest.mark.parametrize(
    ("succeeds", "status"),
    [(True, PaymentStatus.SUCCEEDED), (False, PaymentStatus.FAILED)],
)
async def test_processes_new_payment(
    broker: RabbitBroker,
    container: AsyncContainer,
    settings: Settings,
    succeeds: bool,
    status: PaymentStatus,
) -> None:
    payment = PaymentFactory.build()
    await _save(container, payment)
    (await _gateway(container)).succeeds = succeeds

    await broker.publish(
        {"payment_id": str(payment.id)}, queue=settings.broker.payments_new_queue
    )

    stored = (await _payments(container)).committed[payment.id]
    assert stored.status is status
    assert stored.processed_at is not None


async def test_skips_already_processed_payment(
    broker: RabbitBroker, container: AsyncContainer, settings: Settings
) -> None:
    payment = PaymentFactory.build(
        status=PaymentStatus.SUCCEEDED,
        processed_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    await _save(container, payment)

    await broker.publish(
        {"payment_id": str(payment.id)}, queue=settings.broker.payments_new_queue
    )

    assert (await _gateway(container)).charged == []


async def test_raises_for_unknown_payment(
    broker: RabbitBroker, settings: Settings
) -> None:
    with pytest.raises(PaymentNotFoundError):
        await broker.publish(
            {"payment_id": str(PaymentFactory.build().id)},
            queue=settings.broker.payments_new_queue,
        )


async def test_rejects_invalid_message(
    broker: RabbitBroker, container: AsyncContainer, settings: Settings
) -> None:
    with pytest.raises(ValidationError):
        await broker.publish({"foo": "bar"}, queue=settings.broker.payments_new_queue)

    assert (await _gateway(container)).charged == []

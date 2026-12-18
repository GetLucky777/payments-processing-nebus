import asyncio
import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime

import pytest
from dishka import AsyncContainer
from faststream.rabbit import RabbitBroker, TestRabbitBroker
from pydantic import ValidationError

from src.application.errors import (
    DatabaseError,
    PaymentNotFoundError,
    WebhookError,
)
from src.application.gateway import PaymentGateway
from src.application.repository.payment import PaymentRepository
from src.application.use_cases.process_payment import ProcessPayment
from src.application.webhook import WebhookSender
from src.consumer import create_broker, create_consumer_app
from src.domain.entities import Payment
from src.domain.enums import PaymentStatus
from src.settings import Settings
from tests.factories import PaymentFactory
from tests.unit.fakes import (
    FakePaymentGateway,
    FakePaymentRepository,
    FakeUnitOfWork,
    FakeWebhookSender,
)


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


async def _sender(container: AsyncContainer) -> FakeWebhookSender:
    sender = await container.get(WebhookSender)
    assert isinstance(sender, FakeWebhookSender)
    return sender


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
    [(url, body)] = (await _sender(container)).sent
    assert url == payment.webhook_url
    assert body["payment_id"] == str(payment.id)
    assert body["status"] == status.value


async def test_resends_webhook_for_already_processed_payment(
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
    [(url, body)] = (await _sender(container)).sent
    assert url == payment.webhook_url
    assert body["status"] == "succeeded"


async def test_retries_until_webhook_is_delivered(
    broker: RabbitBroker, container: AsyncContainer, settings: Settings
) -> None:
    payment = PaymentFactory.build()
    await _save(container, payment)
    sender = await _sender(container)
    sender.failures = 2

    await broker.publish(
        {"payment_id": str(payment.id)}, queue=settings.broker.payments_new_queue
    )

    assert sender.calls == 3
    assert len(sender.sent) == 1
    assert len((await _gateway(container)).charged) == 1


async def test_raises_after_three_failed_attempts(
    broker: RabbitBroker, container: AsyncContainer, settings: Settings
) -> None:
    payment = PaymentFactory.build()
    await _save(container, payment)
    sender = await _sender(container)
    sender.failures = 100

    with pytest.raises(WebhookError):
        await broker.publish(
            {"payment_id": str(payment.id)}, queue=settings.broker.payments_new_queue
        )

    stored = (await _payments(container)).committed[payment.id]
    assert sender.calls == 3
    assert stored.status is PaymentStatus.SUCCEEDED
    assert len((await _gateway(container)).charged) == 1


async def test_retries_after_database_error(
    broker: RabbitBroker,
    container: AsyncContainer,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    payment = PaymentFactory.build()
    await _save(container, payment)
    original_commit = FakeUnitOfWork.commit
    commits: list[None] = []

    async def _fail_first_commit(self: FakeUnitOfWork) -> None:
        commits.append(None)
        if len(commits) == 1:
            raise DatabaseError
        await original_commit(self)

    monkeypatch.setattr(FakeUnitOfWork, "commit", _fail_first_commit)

    await broker.publish(
        {"payment_id": str(payment.id)}, queue=settings.broker.payments_new_queue
    )

    stored = (await _payments(container)).committed[payment.id]
    assert stored.status is PaymentStatus.SUCCEEDED
    assert len((await _sender(container)).sent) == 1


async def test_waits_exponentially_between_attempts(
    broker: RabbitBroker,
    container: AsyncContainer,
    settings: Settings,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    settings.retry.initial_delay = 1
    delays: list[float] = []

    async def _sleep(delay: float) -> None:
        delays.append(delay)

    monkeypatch.setattr(asyncio, "sleep", _sleep)
    payment = PaymentFactory.build()
    await _save(container, payment)
    (await _sender(container)).failures = 100

    with pytest.raises(WebhookError):
        await broker.publish(
            {"payment_id": str(payment.id)}, queue=settings.broker.payments_new_queue
        )

    assert delays == [1, 2]


async def test_does_not_retry_unknown_payment(
    broker: RabbitBroker, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    original_execute = ProcessPayment.execute
    calls: list[None] = []

    async def _count_execute(
        self: ProcessPayment, payment_id: uuid.UUID
    ) -> Payment | None:
        calls.append(None)
        return await original_execute(self, payment_id)

    monkeypatch.setattr(ProcessPayment, "execute", _count_execute)

    with pytest.raises(PaymentNotFoundError):
        await broker.publish(
            {"payment_id": str(PaymentFactory.build().id)},
            queue=settings.broker.payments_new_queue,
        )

    assert len(calls) == 1


async def test_rejects_invalid_message(
    broker: RabbitBroker, container: AsyncContainer, settings: Settings
) -> None:
    with pytest.raises(ValidationError):
        await broker.publish({"foo": "bar"}, queue=settings.broker.payments_new_queue)

    assert (await _gateway(container)).charged == []

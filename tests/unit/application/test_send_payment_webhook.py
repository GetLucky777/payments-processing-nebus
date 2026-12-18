import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from dishka import AsyncContainer

from src.application.errors import PaymentNotFoundError, WebhookError
from src.application.repository.payment import PaymentRepository
from src.application.use_cases.send_payment_webhook import SendPaymentWebhook
from src.application.webhook import WebhookSender
from src.domain.entities import Payment
from src.domain.enums import Currency, PaymentStatus
from src.domain.value_objects import Money
from tests.factories import PaymentFactory
from tests.unit.fakes import FakePaymentRepository, FakeWebhookSender

PROCESSED_AT = datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC)


async def _sender(container: AsyncContainer) -> FakeWebhookSender:
    sender = await container.get(WebhookSender)
    assert isinstance(sender, FakeWebhookSender)
    return sender


async def _save(container: AsyncContainer, payment: Payment) -> None:
    payments = await container.get(PaymentRepository)
    assert isinstance(payments, FakePaymentRepository)
    payments.committed[payment.id] = payment


async def _send(container: AsyncContainer, payment_id: uuid.UUID) -> bool:
    async with container() as request:
        use_case = await request.get(SendPaymentWebhook)
        return await use_case.execute(payment_id)


@pytest.mark.parametrize("status", [PaymentStatus.SUCCEEDED, PaymentStatus.FAILED])
async def test_sends_result_to_webhook_url(
    container: AsyncContainer, status: PaymentStatus
) -> None:
    payment = PaymentFactory.build(
        money=Money(amount=Decimal("100.50"), currency=Currency.USD),
        status=status,
        processed_at=PROCESSED_AT,
    )
    await _save(container, payment)

    sent = await _send(container, payment.id)

    assert sent is True
    assert (await _sender(container)).sent == [
        (
            payment.webhook_url,
            {
                "payment_id": str(payment.id),
                "status": status.value,
                "amount": "100.50",
                "currency": "USD",
                "processed_at": "2026-01-02T03:04:05+00:00",
            },
        )
    ]


async def test_does_not_send_for_pending_payment(container: AsyncContainer) -> None:
    payment = PaymentFactory.build()
    await _save(container, payment)

    sent = await _send(container, payment.id)

    assert sent is False
    assert (await _sender(container)).sent == []


async def test_raises_not_found_for_unknown_payment(
    container: AsyncContainer,
) -> None:
    with pytest.raises(PaymentNotFoundError):
        await _send(container, PaymentFactory.build().id)


async def test_propagates_webhook_error(container: AsyncContainer) -> None:
    payment = PaymentFactory.build(
        status=PaymentStatus.SUCCEEDED, processed_at=PROCESSED_AT
    )
    await _save(container, payment)
    (await _sender(container)).failures = 1

    with pytest.raises(WebhookError):
        await _send(container, payment.id)

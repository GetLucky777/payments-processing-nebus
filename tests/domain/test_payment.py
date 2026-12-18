from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from src.domain.entities import Payment
from src.domain.enums import Currency, PaymentStatus
from src.domain.errors import InvalidStatusTransitionError
from src.domain.value_objects import Money

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
LATER = NOW + timedelta(seconds=3)


def make_payment() -> Payment:
    return Payment.create(
        money=Money(Decimal("100.00"), Currency.RUB),
        description="Order #1",
        metadata={"order_id": 1},
        idempotency_key="key-1",
        webhook_url="https://example.com/webhook",
        now=NOW,
    )


def test_create_payment_is_pending() -> None:
    payment = make_payment()

    assert payment.status is PaymentStatus.PENDING
    assert payment.created_at == NOW
    assert payment.processed_at is None
    assert payment.id.version == 7


def test_created_payments_have_unique_ids() -> None:
    assert make_payment().id != make_payment().id


def test_mark_succeeded() -> None:
    payment = make_payment()

    payment.mark_succeeded(LATER)

    assert payment.status is PaymentStatus.SUCCEEDED
    assert payment.processed_at == LATER


def test_mark_failed() -> None:
    payment = make_payment()

    payment.mark_failed(LATER)

    assert payment.status is PaymentStatus.FAILED
    assert payment.processed_at == LATER


@pytest.mark.parametrize("finish", [Payment.mark_succeeded, Payment.mark_failed])
@pytest.mark.parametrize("finish_again", [Payment.mark_succeeded, Payment.mark_failed])
def test_final_status_cannot_be_changed(finish, finish_again) -> None:
    payment = make_payment()
    finish(payment, LATER)
    status_before = payment.status

    with pytest.raises(InvalidStatusTransitionError):
        finish_again(payment, LATER + timedelta(seconds=1))

    assert payment.status is status_before
    assert payment.processed_at == LATER


def test_payments_equal_by_id() -> None:
    payment = make_payment()
    same = replace(payment, description="changed")

    assert payment == same
    assert hash(payment) == hash(same)
    assert payment != make_payment()

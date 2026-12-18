from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

from src.domain.entities import Payment
from src.domain.enums import PaymentStatus
from src.domain.errors import InvalidStatusTransitionError
from tests.factories import MoneyFactory, PaymentFactory

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)
LATER = NOW + timedelta(seconds=3)


@pytest.fixture
def create_kwargs() -> dict[str, Any]:
    return {
        "money": MoneyFactory.build(),
        "description": "Order #1",
        "metadata": {"order_id": 1},
        "idempotency_key": "key-1",
        "webhook_url": "https://example.com/webhook",
        "now": NOW,
    }


def test_create_payment_is_pending(create_kwargs: dict[str, Any]) -> None:
    payment = Payment.create(**create_kwargs)

    assert payment.money == create_kwargs["money"]
    assert payment.description == create_kwargs["description"]
    assert payment.metadata == create_kwargs["metadata"]
    assert payment.idempotency_key == create_kwargs["idempotency_key"]
    assert payment.webhook_url == create_kwargs["webhook_url"]
    assert payment.status is PaymentStatus.PENDING
    assert payment.created_at == NOW
    assert payment.processed_at is None
    assert payment.id.version == 7


def test_created_payments_have_unique_ids(create_kwargs: dict[str, Any]) -> None:
    assert Payment.create(**create_kwargs).id != Payment.create(**create_kwargs).id


def test_mark_succeeded() -> None:
    payment = PaymentFactory.build()

    payment.mark_succeeded(LATER)

    assert payment.status is PaymentStatus.SUCCEEDED
    assert payment.processed_at == LATER


def test_mark_failed() -> None:
    payment = PaymentFactory.build()

    payment.mark_failed(LATER)

    assert payment.status is PaymentStatus.FAILED
    assert payment.processed_at == LATER


@pytest.mark.parametrize("finish", [Payment.mark_succeeded, Payment.mark_failed])
@pytest.mark.parametrize("finish_again", [Payment.mark_succeeded, Payment.mark_failed])
def test_final_status_cannot_be_changed(finish, finish_again) -> None:
    payment = PaymentFactory.build()
    finish(payment, LATER)
    status_before = payment.status

    with pytest.raises(InvalidStatusTransitionError):
        finish_again(payment, LATER + timedelta(seconds=1))

    assert payment.status is status_before
    assert payment.processed_at == LATER


def test_payments_equal_by_id() -> None:
    payment = PaymentFactory.build()
    same = replace(payment, description="changed")

    assert payment == same
    assert hash(payment) == hash(same)
    assert payment != PaymentFactory.build()

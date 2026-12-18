import uuid
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

import httpx
import pytest
from dishka import AsyncContainer

from src.application.errors import DatabaseError
from src.application.repository.outbox import OutboxRepository
from src.application.repository.payment import PaymentRepository
from src.domain.enums import Currency, PaymentStatus
from tests.factories import PaymentFactory
from tests.unit.fakes import FakeOutboxRepository, FakePaymentRepository, FakeUnitOfWork

URL = "/api/v1/payments"


@pytest.fixture
def body() -> dict[str, Any]:
    return {
        "amount": "100.50",
        "currency": "USD",
        "description": "Оплата заказа",
        "metadata": {"order_id": 42},
        "webhook_url": "https://example.com/webhook",
    }


async def _payments(container: AsyncContainer) -> FakePaymentRepository:
    payments = await container.get(PaymentRepository)
    assert isinstance(payments, FakePaymentRepository)
    return payments


async def _outbox(container: AsyncContainer) -> FakeOutboxRepository:
    outbox = await container.get(OutboxRepository)
    assert isinstance(outbox, FakeOutboxRepository)
    return outbox


async def test_create_payment_accepts_payment(
    client: httpx.AsyncClient, container: AsyncContainer, body: dict[str, Any]
) -> None:
    response = await client.post(URL, json=body, headers={"Idempotency-Key": "key-1"})

    assert response.status_code == 202
    data = response.json()
    payments = await _payments(container)
    [payment] = payments.committed.values()
    assert data == {
        "payment_id": str(payment.id),
        "status": "pending",
        "created_at": payment.created_at.isoformat().replace("+00:00", "Z"),
    }
    assert payment.money.amount == Decimal("100.50")
    assert payment.money.currency is Currency.USD
    assert payment.description == body["description"]
    assert payment.metadata == body["metadata"]
    assert payment.webhook_url == body["webhook_url"]
    assert payment.idempotency_key == "key-1"
    assert len((await _outbox(container)).committed) == 1


async def test_create_payment_returns_same_payment_for_same_idempotency_key(
    client: httpx.AsyncClient, container: AsyncContainer, body: dict[str, Any]
) -> None:
    first = await client.post(URL, json=body, headers={"Idempotency-Key": "key-1"})

    second = await client.post(URL, json=body, headers={"Idempotency-Key": "key-1"})

    assert second.status_code == 202
    assert second.json() == first.json()
    assert len((await _payments(container)).committed) == 1
    assert len((await _outbox(container)).committed) == 1


async def test_create_payment_requires_idempotency_key(
    client: httpx.AsyncClient, container: AsyncContainer, body: dict[str, Any]
) -> None:
    response = await client.post(URL, json=body)

    assert response.status_code == 422
    assert (await _payments(container)).committed == {}


@pytest.mark.parametrize("key", ["", "k" * 256])
async def test_create_payment_rejects_invalid_idempotency_key(
    client: httpx.AsyncClient,
    container: AsyncContainer,
    body: dict[str, Any],
    key: str,
) -> None:
    response = await client.post(URL, json=body, headers={"Idempotency-Key": key})

    assert response.status_code == 422
    assert (await _payments(container)).committed == {}


async def test_create_payment_accepts_idempotency_key_of_max_length(
    client: httpx.AsyncClient, body: dict[str, Any]
) -> None:
    response = await client.post(URL, json=body, headers={"Idempotency-Key": "k" * 255})

    assert response.status_code == 202


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("amount", "0"),
        ("amount", "-1"),
        ("amount", "10.001"),
        ("amount", "1" * 17),
        ("currency", "GBP"),
        ("webhook_url", "not-a-url"),
    ],
)
async def test_create_payment_rejects_invalid_body(
    client: httpx.AsyncClient,
    container: AsyncContainer,
    body: dict[str, Any],
    field: str,
    value: str,
) -> None:
    response = await client.post(
        URL, json={**body, field: value}, headers={"Idempotency-Key": "key-1"}
    )

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]
    assert (await _payments(container)).committed == {}


@pytest.mark.parametrize(
    "field", ["amount", "currency", "description", "metadata", "webhook_url"]
)
async def test_create_payment_requires_body_field(
    client: httpx.AsyncClient, body: dict[str, Any], field: str
) -> None:
    del body[field]

    response = await client.post(URL, json=body, headers={"Idempotency-Key": "key-1"})

    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"] == ["body", field]


async def test_create_payment_returns_503_on_database_error(
    client: httpx.AsyncClient,
    container: AsyncContainer,
    body: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    async def _raise_database_error(self: FakeUnitOfWork) -> None:
        raise DatabaseError

    monkeypatch.setattr(FakeUnitOfWork, "commit", _raise_database_error)

    response = await client.post(URL, json=body, headers={"Idempotency-Key": "key-1"})

    assert response.status_code == 503
    assert response.json() == {"detail": "Service temporarily unavailable"}
    assert (await _payments(container)).committed == {}


async def test_get_payment_returns_payment(
    client: httpx.AsyncClient, container: AsyncContainer
) -> None:
    payment = PaymentFactory.build(
        status=PaymentStatus.SUCCEEDED,
        processed_at=datetime(2026, 1, 2, 3, 4, 5, tzinfo=UTC),
    )
    payments = await _payments(container)
    payments.committed[payment.id] = payment

    response = await client.get(f"{URL}/{payment.id}")

    assert response.status_code == 200
    assert response.json() == {
        "payment_id": str(payment.id),
        "amount": str(payment.money.amount),
        "currency": payment.money.currency.value,
        "description": payment.description,
        "metadata": payment.metadata,
        "status": payment.status.value,
        "idempotency_key": payment.idempotency_key,
        "webhook_url": payment.webhook_url,
        "created_at": payment.created_at.isoformat().replace("+00:00", "Z"),
        "processed_at": "2026-01-02T03:04:05Z",
    }


async def test_get_payment_returns_404_for_unknown_payment(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get(f"{URL}/{uuid.uuid7()}")

    assert response.status_code == 404
    assert response.json() == {"detail": "Payment not found"}


async def test_get_payment_rejects_invalid_payment_id(
    client: httpx.AsyncClient,
) -> None:
    response = await client.get(f"{URL}/not-a-uuid")

    assert response.status_code == 422


@pytest.mark.parametrize(
    "api_key",
    [None, b"wrong-key", "ключ".encode()],
    ids=["missing", "wrong", "non-ascii"],
)
@pytest.mark.parametrize("method", ["POST", "GET"])
async def test_rejects_request_without_valid_api_key(
    client: httpx.AsyncClient,
    container: AsyncContainer,
    body: dict[str, Any],
    api_key: bytes | None,
    method: str,
) -> None:
    del client.headers["X-API-Key"]
    headers = {b"Idempotency-Key": b"key-1"}
    if api_key is not None:
        headers[b"X-API-Key"] = api_key
    url = URL if method == "POST" else f"{URL}/{uuid.uuid7()}"

    response = await client.request(method, url, json=body, headers=headers)

    assert response.status_code == 401
    assert response.json() == {"detail": "Invalid API key"}
    assert (await _payments(container)).committed == {}

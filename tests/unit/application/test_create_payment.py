from collections.abc import Callable
from datetime import UTC, datetime

import pytest
from dishka import AsyncContainer

from src.application.dto import CreatePaymentDTO
from src.application.errors import DatabaseError, PaymentAlreadyExistsError
from src.application.repository.outbox import OutboxRepository
from src.application.repository.payment import PaymentRepository
from src.application.uow import UnitOfWork
from src.application.use_cases.create_payment import CreatePayment
from src.domain.entities import Payment
from src.domain.enums import PaymentStatus
from src.infrastructure.config import Settings
from tests.factories import CreatePaymentDTOFactory, PaymentFactory
from tests.unit.fakes import FakeOutboxRepository, FakePaymentRepository, FakeUnitOfWork


@pytest.fixture
def dto() -> CreatePaymentDTO:
    return CreatePaymentDTOFactory.build()


async def _create(
    container: AsyncContainer,
    dto: CreatePaymentDTO,
    before_commit: Callable[[], None] | None = None,
) -> Payment:
    async with container() as request:
        uow = await request.get(UnitOfWork)
        assert isinstance(uow, FakeUnitOfWork)
        uow.before_commit = before_commit
        use_case = await request.get(CreatePayment)
        return await use_case.execute(dto)


async def test_creates_pending_payment(
    container: AsyncContainer, dto: CreatePaymentDTO
) -> None:
    before = datetime.now(UTC)

    payment = await _create(container, dto)

    payments = await container.get(PaymentRepository)
    assert isinstance(payments, FakePaymentRepository)
    assert payment.money == dto.money
    assert payment.description == dto.description
    assert payment.metadata == dto.metadata
    assert payment.webhook_url == dto.webhook_url
    assert payment.idempotency_key == dto.idempotency_key
    assert payment.status is PaymentStatus.PENDING
    assert before <= payment.created_at <= datetime.now(UTC)
    assert list(payments.committed.values()) == [payment]


async def test_adds_outbox_message_for_new_payment(
    container: AsyncContainer, dto: CreatePaymentDTO, settings: Settings
) -> None:
    payment = await _create(container, dto)

    outbox = await container.get(OutboxRepository)
    assert isinstance(outbox, FakeOutboxRepository)
    [message] = outbox.committed
    assert message.queue_name == settings.broker.payments_new_queue
    assert message.payload == {"payment_id": str(payment.id)}
    assert message.created_at == payment.created_at
    assert message.published_at is None


async def test_returns_existing_payment_for_same_idempotency_key(
    container: AsyncContainer, dto: CreatePaymentDTO
) -> None:
    first = await _create(container, dto)

    second = await _create(container, dto)

    payments = await container.get(PaymentRepository)
    assert isinstance(payments, FakePaymentRepository)
    outbox = await container.get(OutboxRepository)
    assert isinstance(outbox, FakeOutboxRepository)
    assert second == first
    assert list(payments.committed.values()) == [first]
    assert len(outbox.committed) == 1


async def test_returns_concurrent_payment_when_key_taken_before_commit(
    container: AsyncContainer, dto: CreatePaymentDTO
) -> None:
    payments = await container.get(PaymentRepository)
    assert isinstance(payments, FakePaymentRepository)
    outbox = await container.get(OutboxRepository)
    assert isinstance(outbox, FakeOutboxRepository)
    concurrent = PaymentFactory.build(idempotency_key=dto.idempotency_key)

    def _commit_concurrent_payment() -> None:
        payments.committed[concurrent.id] = concurrent

    payment = await _create(container, dto, _commit_concurrent_payment)

    assert payment == concurrent
    assert list(payments.committed.values()) == [concurrent]
    assert outbox.committed == []


async def test_reraises_payment_already_exists_when_payment_not_found(
    container: AsyncContainer, dto: CreatePaymentDTO
) -> None:
    def _raise_already_exists() -> None:
        raise PaymentAlreadyExistsError

    with pytest.raises(PaymentAlreadyExistsError):
        await _create(container, dto, _raise_already_exists)


async def test_database_error_propagates_without_saving(
    container: AsyncContainer, dto: CreatePaymentDTO
) -> None:
    def _raise_database_error() -> None:
        raise DatabaseError

    with pytest.raises(DatabaseError):
        await _create(container, dto, _raise_database_error)

    payments = await container.get(PaymentRepository)
    assert isinstance(payments, FakePaymentRepository)
    outbox = await container.get(OutboxRepository)
    assert isinstance(outbox, FakeOutboxRepository)
    assert payments.committed == {}
    assert outbox.committed == []

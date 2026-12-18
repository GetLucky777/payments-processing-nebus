import asyncio
from dataclasses import asdict
from datetime import UTC, datetime

import pytest
from dishka import AsyncContainer
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.domain.entities import Payment
from src.domain.enums import PaymentStatus
from src.infrastructure.db.repository.payment import SqlAlchemyPaymentRepository
from tests.factories import PaymentFactory


async def _save(container: AsyncContainer, payment: Payment) -> None:
    async with container() as request:
        session = await request.get(AsyncSession)
        async with session.begin():
            await SqlAlchemyPaymentRepository(session).add(payment)


async def _load(container: AsyncContainer, payment: Payment) -> Payment | None:
    async with container() as request:
        session = await request.get(AsyncSession)
        return await SqlAlchemyPaymentRepository(session).get_by_ident(payment.id)


async def _get_for_update(
    container: AsyncContainer, payment: Payment
) -> Payment | None:
    async with container() as request:
        session = await request.get(AsyncSession)
        async with session.begin():
            return await SqlAlchemyPaymentRepository(session).get_by_ident_for_update(
                payment.id
            )


async def test_add_and_get_by_ident(container: AsyncContainer) -> None:
    payment = PaymentFactory.build()
    await _save(container, payment)

    found = await _load(container, payment)

    assert found is not None
    assert asdict(found) == asdict(payment)


async def test_get_by_ident_returns_none_when_missing(
    container: AsyncContainer,
) -> None:
    assert await _load(container, PaymentFactory.build()) is None


async def test_get_by_idempotency_key(container: AsyncContainer) -> None:
    payment = PaymentFactory.build()
    await _save(container, payment)
    await _save(container, PaymentFactory.build())

    async with container() as request:
        session = await request.get(AsyncSession)
        found = await SqlAlchemyPaymentRepository(session).get_by_idempotency_key(
            payment.idempotency_key
        )

    assert found is not None
    assert asdict(found) == asdict(payment)


async def test_get_by_idempotency_key_returns_none_when_missing(
    container: AsyncContainer,
) -> None:
    await _save(container, PaymentFactory.build())

    async with container() as request:
        session = await request.get(AsyncSession)
        found = await SqlAlchemyPaymentRepository(session).get_by_idempotency_key(
            "unknown"
        )

    assert found is None


async def test_duplicate_idempotency_key_rejected(container: AsyncContainer) -> None:
    payment = PaymentFactory.build()
    await _save(container, payment)

    with pytest.raises(IntegrityError):
        await _save(
            container,
            PaymentFactory.build(idempotency_key=payment.idempotency_key),
        )


async def test_update(container: AsyncContainer) -> None:
    payment = PaymentFactory.build()
    await _save(container, payment)
    processed_at = datetime.now(UTC)

    async with container() as request:
        session = await request.get(AsyncSession)
        async with session.begin():
            repository = SqlAlchemyPaymentRepository(session)
            loaded = await repository.get_by_ident(payment.id)
            assert loaded is not None
            loaded.mark_succeeded(processed_at)
            await repository.update(loaded)

    found = await _load(container, payment)

    assert found is not None
    assert found.status is PaymentStatus.SUCCEEDED
    assert found.processed_at == processed_at


async def test_update_does_not_touch_other_payments(
    container: AsyncContainer,
) -> None:
    payment = PaymentFactory.build()
    other = PaymentFactory.build()
    await _save(container, payment)
    await _save(container, other)

    payment.mark_failed(datetime.now(UTC))
    async with container() as request:
        session = await request.get(AsyncSession)
        async with session.begin():
            await SqlAlchemyPaymentRepository(session).update(payment)

    found = await _load(container, other)

    assert found is not None
    assert found.status is PaymentStatus.PENDING
    assert found.processed_at is None


async def test_get_by_ident_for_update_returns_payment(
    container: AsyncContainer,
) -> None:
    payment = PaymentFactory.build()
    await _save(container, payment)

    found = await _get_for_update(container, payment)

    assert found is not None
    assert asdict(found) == asdict(payment)


async def test_get_by_ident_for_update_returns_none_when_missing(
    container: AsyncContainer,
) -> None:
    found = await _get_for_update(container, PaymentFactory.build())

    assert found is None


async def test_get_by_ident_for_update_waits_for_lock_holder(
    container: AsyncContainer,
) -> None:
    payment = PaymentFactory.build()
    await _save(container, payment)

    async with container() as request:
        session = await request.get(AsyncSession)
        async with session.begin():
            repository = SqlAlchemyPaymentRepository(session)
            locked = await repository.get_by_ident_for_update(payment.id)
            assert locked is not None
            waiting = asyncio.create_task(_get_for_update(container, payment))
            await asyncio.sleep(0.3)
            assert not waiting.done()
            locked.mark_succeeded(datetime.now(UTC))
            await repository.update(locked)

    found = await asyncio.wait_for(waiting, timeout=5)

    assert found is not None
    assert found.status is PaymentStatus.SUCCEEDED


async def test_get_by_ident_does_not_wait_for_lock(
    container: AsyncContainer,
) -> None:
    payment = PaymentFactory.build()
    await _save(container, payment)

    async with container() as request:
        session = await request.get(AsyncSession)
        async with session.begin():
            locked = await SqlAlchemyPaymentRepository(session).get_by_ident_for_update(
                payment.id
            )
            assert locked is not None
            found = await asyncio.wait_for(_load(container, payment), timeout=2)

    assert found is not None
    assert found.status is PaymentStatus.PENDING

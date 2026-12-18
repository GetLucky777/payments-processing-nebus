import uuid

import pytest
from dishka import AsyncContainer
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.errors import DatabaseError, PaymentAlreadyExistsError
from src.application.outbox import OutboxMessage
from src.application.uow import UnitOfWork
from src.domain.entities import Payment
from src.infrastructure.db.uow import SqlAlchemyUnitOfWork
from tests.factories import OutboxMessageFactory, PaymentFactory


async def _save(container: AsyncContainer, payment: Payment) -> None:
    async with container() as request:
        uow = await request.get(UnitOfWork)
        async with uow:
            await uow.payments.add(payment)
            await uow.commit()


async def _load_payment(container: AsyncContainer, ident: uuid.UUID) -> Payment | None:
    async with container() as request:
        uow = await request.get(UnitOfWork)
        async with uow:
            return await uow.payments.get_by_ident(ident)


async def _load_outbox(container: AsyncContainer) -> list[OutboxMessage]:
    async with container() as request:
        uow = await request.get(UnitOfWork)
        async with uow:
            return await uow.outbox.get_unpublished(100)


async def test_commit_persists_payment_and_outbox_message(
    container: AsyncContainer,
) -> None:
    payment = PaymentFactory.build()
    message = OutboxMessageFactory.build()

    async with container() as request:
        uow = await request.get(UnitOfWork)
        async with uow:
            await uow.payments.add(payment)
            await uow.outbox.add(message)
            await uow.commit()

    assert await _load_payment(container, payment.id) is not None
    assert [m.ident for m in await _load_outbox(container)] == [message.ident]


async def test_changes_discarded_without_commit(container: AsyncContainer) -> None:
    payment = PaymentFactory.build()

    async with container() as request:
        uow = await request.get(UnitOfWork)
        async with uow:
            await uow.payments.add(payment)
            await uow.outbox.add(OutboxMessageFactory.build())

    assert await _load_payment(container, payment.id) is None
    assert await _load_outbox(container) == []


async def test_changes_discarded_on_exception(container: AsyncContainer) -> None:
    payment = PaymentFactory.build()

    with pytest.raises(RuntimeError):
        async with container() as request:
            uow = await request.get(UnitOfWork)
            async with uow:
                await uow.payments.add(payment)
                await uow.outbox.add(OutboxMessageFactory.build())
                raise RuntimeError

    assert await _load_payment(container, payment.id) is None
    assert await _load_outbox(container) == []


async def test_exit_rolls_back_uncommitted_changes(
    container: AsyncContainer,
) -> None:
    payment = PaymentFactory.build()

    async with container() as request:
        session = await request.get(AsyncSession)
        async with SqlAlchemyUnitOfWork(session) as uow:
            await uow.payments.add(payment)
        await session.commit()

    assert await _load_payment(container, payment.id) is None


async def test_rollback_discards_changes(container: AsyncContainer) -> None:
    discarded = PaymentFactory.build()
    committed = PaymentFactory.build()

    async with container() as request:
        uow = await request.get(UnitOfWork)
        async with uow:
            await uow.payments.add(discarded)
            await uow.rollback()
            await uow.payments.add(committed)
            await uow.commit()

    assert await _load_payment(container, discarded.id) is None
    assert await _load_payment(container, committed.id) is not None


async def test_duplicate_idempotency_key_raises_payment_already_exists(
    container: AsyncContainer,
) -> None:
    existing = PaymentFactory.build()
    await _save(container, existing)
    duplicate = PaymentFactory.build(idempotency_key=existing.idempotency_key)

    async with container() as request:
        uow = await request.get(UnitOfWork)
        async with uow:
            await uow.payments.add(duplicate)
            await uow.outbox.add(OutboxMessageFactory.build())
            with pytest.raises(PaymentAlreadyExistsError) as exc_info:
                await uow.commit()

    assert isinstance(exc_info.value.__cause__, IntegrityError)
    assert await _load_payment(container, duplicate.id) is None
    assert await _load_outbox(container) == []


async def test_unit_of_work_usable_after_payment_already_exists(
    container: AsyncContainer,
) -> None:
    existing = PaymentFactory.build()
    await _save(container, existing)

    async with container() as request:
        uow = await request.get(UnitOfWork)
        async with uow:
            await uow.payments.add(
                PaymentFactory.build(idempotency_key=existing.idempotency_key)
            )
            with pytest.raises(PaymentAlreadyExistsError):
                await uow.commit()
            found = await uow.payments.get_by_idempotency_key(existing.idempotency_key)

    assert found == existing


async def test_other_integrity_error_raises_database_error(
    container: AsyncContainer,
) -> None:
    existing = PaymentFactory.build()
    await _save(container, existing)

    async with container() as request:
        uow = await request.get(UnitOfWork)
        async with uow:
            await uow.payments.add(PaymentFactory.build(id=existing.id))
            with pytest.raises(DatabaseError) as exc_info:
                await uow.commit()

    assert not isinstance(exc_info.value, PaymentAlreadyExistsError)
    assert isinstance(exc_info.value.__cause__, IntegrityError)


async def test_database_failure_on_commit_raises_database_error(
    container: AsyncContainer,
) -> None:
    payment = PaymentFactory.build(idempotency_key="k" * 256)

    async with container() as request:
        uow = await request.get(UnitOfWork)
        async with uow:
            await uow.payments.add(payment)
            with pytest.raises(DatabaseError):
                await uow.commit()

    assert await _load_payment(container, payment.id) is None

from dataclasses import asdict
from datetime import UTC, datetime, timedelta

from dishka import AsyncContainer
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.application.outbox import OutboxMessage
from src.infrastructure.db.models import OutboxModel
from src.infrastructure.db.repository.outbox import SqlAlchemyOutboxRepository
from tests.factories import OutboxMessageFactory

NOW = datetime(2026, 1, 1, 12, 0, tzinfo=UTC)


async def _save(container: AsyncContainer, *messages: OutboxMessage) -> None:
    async with container() as request:
        session = await request.get(AsyncSession)
        async with session.begin():
            repository = SqlAlchemyOutboxRepository(session)
            for message in messages:
                await repository.add(message)


async def _get_unpublished(
    container: AsyncContainer, limit: int
) -> list[OutboxMessage]:
    async with container() as request:
        session = await request.get(AsyncSession)
        async with session.begin():
            return await SqlAlchemyOutboxRepository(session).get_unpublished(limit)


async def test_add_and_get_unpublished(container: AsyncContainer) -> None:
    message = OutboxMessageFactory.build()
    await _save(container, message)

    found = await _get_unpublished(container, 10)

    assert [asdict(m) for m in found] == [asdict(message)]


async def test_get_unpublished_orders_by_created_at_and_respects_limit(
    container: AsyncContainer,
) -> None:
    third = OutboxMessageFactory.build(created_at=NOW + timedelta(seconds=2))
    first = OutboxMessageFactory.build(created_at=NOW)
    second = OutboxMessageFactory.build(created_at=NOW + timedelta(seconds=1))
    for message in (third, second, first):
        await _save(container, message)

    found = await _get_unpublished(container, 2)

    assert [m.ident for m in found] == [first.ident, second.ident]


async def test_mark_published(container: AsyncContainer) -> None:
    published, other = (
        OutboxMessageFactory.build(created_at=NOW),
        OutboxMessageFactory.build(created_at=NOW + timedelta(seconds=1)),
    )
    await _save(container, published, other)
    published_at = NOW + timedelta(minutes=1)

    async with container() as request:
        session = await request.get(AsyncSession)
        async with session.begin():
            await SqlAlchemyOutboxRepository(session).mark_published(
                [published.ident], published_at
            )

    found = await _get_unpublished(container, 10)
    async with container() as request:
        session = await request.get(AsyncSession)
        rows = await session.execute(select(OutboxModel.id, OutboxModel.published_at))
        published_at_by_ident = dict(rows.all())

    assert [m.ident for m in found] == [other.ident]
    assert published_at_by_ident == {
        published.ident: published_at,
        other.ident: None,
    }


async def test_get_unpublished_skips_locked_messages(
    container: AsyncContainer,
) -> None:
    first, second, third = (
        OutboxMessageFactory.build(created_at=NOW),
        OutboxMessageFactory.build(created_at=NOW + timedelta(seconds=1)),
        OutboxMessageFactory.build(created_at=NOW + timedelta(seconds=2)),
    )
    await _save(container, first, second, third)

    async with container() as request:
        session = await request.get(AsyncSession)
        async with session.begin():
            locked = await SqlAlchemyOutboxRepository(session).get_unpublished(2)
            available = await _get_unpublished(container, 10)

    assert [m.ident for m in locked] == [first.ident, second.ident]
    assert [m.ident for m in available] == [third.ident]

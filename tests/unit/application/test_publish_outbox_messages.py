from datetime import UTC, datetime, timedelta

import pytest
from dishka import AsyncContainer

from src.application.errors import BrokerError
from src.application.outbox import OutboxMessage
from src.application.publisher import MessagePublisher
from src.application.repository.outbox import OutboxRepository
from src.application.use_cases.publish_outbox_messages import PublishOutboxMessages
from tests.factories import OutboxMessageFactory
from tests.unit.fakes import FakeMessagePublisher, FakeOutboxRepository


async def _outbox(container: AsyncContainer) -> FakeOutboxRepository:
    outbox = await container.get(OutboxRepository)
    assert isinstance(outbox, FakeOutboxRepository)
    return outbox


async def _publisher(container: AsyncContainer) -> FakeMessagePublisher:
    publisher = await container.get(MessagePublisher)
    assert isinstance(publisher, FakeMessagePublisher)
    return publisher


async def _save(container: AsyncContainer, count: int) -> list[OutboxMessage]:
    outbox = await _outbox(container)
    start = datetime(2026, 1, 1, tzinfo=UTC)
    messages = [
        OutboxMessageFactory.build(created_at=start + timedelta(seconds=i))
        for i in range(count)
    ]
    outbox.committed.extend(messages)
    return messages


async def _publish(container: AsyncContainer, batch_size: int = 10) -> int:
    async with container() as request:
        use_case = await request.get(PublishOutboxMessages)
        return await use_case.execute(batch_size)


async def test_publishes_messages_and_marks_them_published(
    container: AsyncContainer,
) -> None:
    messages = await _save(container, 3)

    count = await _publish(container)

    publisher = await _publisher(container)
    assert count == 3
    assert publisher.published == [(m.queue_name, m.payload) for m in messages]
    assert all(m.published_at is not None for m in messages)


async def test_does_nothing_without_unpublished_messages(
    container: AsyncContainer,
) -> None:
    count = await _publish(container)

    publisher = await _publisher(container)
    assert count == 0
    assert publisher.published == []


async def test_publishes_at_most_batch_size_oldest_messages(
    container: AsyncContainer,
) -> None:
    messages = await _save(container, 3)

    count = await _publish(container, batch_size=2)

    publisher = await _publisher(container)
    assert count == 2
    assert publisher.published == [(m.queue_name, m.payload) for m in messages[:2]]
    assert messages[2].published_at is None


async def test_does_not_republish_published_messages(
    container: AsyncContainer,
) -> None:
    await _save(container, 2)
    await _publish(container)

    count = await _publish(container)

    publisher = await _publisher(container)
    assert count == 0
    assert len(publisher.published) == 2


async def test_marks_sent_messages_when_broker_fails_in_the_middle(
    container: AsyncContainer,
) -> None:
    messages = await _save(container, 3)
    publisher = await _publisher(container)
    publisher.fail_after = 1

    with pytest.raises(BrokerError):
        await _publish(container)

    assert publisher.published == [(messages[0].queue_name, messages[0].payload)]
    assert messages[0].published_at is not None
    assert messages[1].published_at is None
    assert messages[2].published_at is None


async def test_publishes_rest_after_broker_recovers(
    container: AsyncContainer,
) -> None:
    messages = await _save(container, 3)
    publisher = await _publisher(container)
    publisher.fail_after = 1
    with pytest.raises(BrokerError):
        await _publish(container)
    publisher.fail_after = None

    count = await _publish(container)

    assert count == 2
    assert publisher.published == [(m.queue_name, m.payload) for m in messages]
    assert all(m.published_at is not None for m in messages)

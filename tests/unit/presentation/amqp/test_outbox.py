import asyncio
import logging
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta

import pytest
from dishka import AsyncContainer

from src.application.outbox import OutboxMessage
from src.application.publisher import MessagePublisher
from src.application.repository.outbox import OutboxRepository
from src.presentation.amqp.outbox import OutboxPublishingTask
from src.settings import OutboxSettings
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


async def _wait_until(condition: Callable[[], bool], timeout: float = 1.0) -> None:
    async with asyncio.timeout(timeout):
        while not condition():
            await asyncio.sleep(0.01)


async def test_publishes_all_messages_in_several_batches(
    container: AsyncContainer,
) -> None:
    messages = await _save(container, 5)
    publisher = await _publisher(container)
    task = OutboxPublishingTask(
        container, OutboxSettings(batch_size=2, poll_interval=10)
    )

    await task.start()
    await _wait_until(lambda: len(publisher.published) == 5)
    await task.stop()

    assert publisher.published == [(m.queue_name, m.payload) for m in messages]
    assert all(m.published_at is not None for m in messages)


async def test_publishes_messages_added_while_running(
    container: AsyncContainer,
) -> None:
    publisher = await _publisher(container)
    task = OutboxPublishingTask(
        container, OutboxSettings(batch_size=10, poll_interval=0.01)
    )

    await task.start()
    messages = await _save(container, 2)
    await _wait_until(lambda: len(publisher.published) == 2)
    await task.stop()

    assert publisher.published == [(m.queue_name, m.payload) for m in messages]


async def test_keeps_running_after_broker_error(
    container: AsyncContainer, caplog: pytest.LogCaptureFixture
) -> None:
    messages = await _save(container, 2)
    publisher = await _publisher(container)
    publisher.fail_after = 0
    task = OutboxPublishingTask(
        container, OutboxSettings(batch_size=10, poll_interval=0.01)
    )

    with caplog.at_level(logging.ERROR):
        await task.start()
        await _wait_until(lambda: "outbox" in caplog.text)
        publisher.fail_after = None
        await _wait_until(lambda: len(publisher.published) == 2)
        await task.stop()

    assert publisher.published == [(m.queue_name, m.payload) for m in messages]


async def test_stop_does_not_wait_for_poll_interval(
    container: AsyncContainer,
) -> None:
    task = OutboxPublishingTask(
        container, OutboxSettings(batch_size=10, poll_interval=60)
    )
    await task.start()
    await asyncio.sleep(0.05)

    started = time.monotonic()
    await task.stop()

    assert time.monotonic() - started < 1

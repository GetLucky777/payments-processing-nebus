import asyncio
import json
import uuid
from collections.abc import AsyncIterator

import pytest
from aio_pika.abc import AbstractChannel, AbstractIncomingMessage
from faststream.rabbit import RabbitBroker

from src.consumer import create_broker
from src.infrastructure.broker.topology import (
    declare_dead_letter_queue,
    payments_new_queue,
)
from src.settings import BrokerSettings


class _Handler:
    def __init__(self) -> None:
        self.fails = False
        self.received: list[dict[str, str]] = []

    async def __call__(self, message: dict[str, str]) -> None:
        self.received.append(message)
        if self.fails:
            raise RuntimeError


@pytest.fixture
def settings(broker_settings: BrokerSettings) -> BrokerSettings:
    suffix = uuid.uuid4().hex[:8]
    return broker_settings.model_copy(
        update={
            "payments_new_queue": f"payments.new.{suffix}",
            "dead_letter_exchange": f"payments.dlx.{suffix}",
            "payments_dead_letter_queue": f"payments.new.dlq.{suffix}",
        }
    )


@pytest.fixture
def handler() -> _Handler:
    return _Handler()


@pytest.fixture
async def broker(
    settings: BrokerSettings, handler: _Handler
) -> AsyncIterator[RabbitBroker]:
    broker = create_broker(settings)
    broker.subscriber(payments_new_queue(settings))(handler)
    await declare_dead_letter_queue(broker, settings)
    await broker.start()
    yield broker
    await broker.stop()


async def _wait_for_message(
    channel: AbstractChannel, queue_name: str
) -> AbstractIncomingMessage | None:
    queue = await channel.get_queue(queue_name)
    for _ in range(50):
        message = await queue.get(fail=False)
        if message is not None:
            await message.ack()
            return message
        await asyncio.sleep(0.05)
    return None


async def test_failed_message_goes_to_dead_letter_queue(
    broker: RabbitBroker,
    handler: _Handler,
    settings: BrokerSettings,
    amqp_channel: AbstractChannel,
) -> None:
    handler.fails = True

    await broker.publish(
        {"payment_id": "abc"}, queue=settings.payments_new_queue, persist=True
    )

    message = await _wait_for_message(amqp_channel, settings.payments_dead_letter_queue)
    assert message is not None
    assert json.loads(message.body) == {"payment_id": "abc"}
    deaths = message.headers["x-death"]
    assert isinstance(deaths, list)
    [death] = deaths
    assert isinstance(death, dict)
    assert death["queue"] == settings.payments_new_queue
    assert death["reason"] == "rejected"
    assert handler.received == [{"payment_id": "abc"}]


async def test_processed_message_does_not_go_to_dead_letter_queue(
    broker: RabbitBroker,
    handler: _Handler,
    settings: BrokerSettings,
    amqp_channel: AbstractChannel,
) -> None:
    await broker.publish({"payment_id": "abc"}, queue=settings.payments_new_queue)
    for _ in range(50):
        if handler.received:
            break
        await asyncio.sleep(0.05)

    queue = await amqp_channel.get_queue(settings.payments_dead_letter_queue)
    assert handler.received == [{"payment_id": "abc"}]
    assert await queue.get(fail=False) is None


async def test_declares_durable_dead_letter_queue(
    broker: RabbitBroker, settings: BrokerSettings, amqp_channel: AbstractChannel
) -> None:
    queue = await amqp_channel.declare_queue(
        settings.payments_dead_letter_queue, durable=True, passive=True
    )

    assert queue.name == settings.payments_dead_letter_queue

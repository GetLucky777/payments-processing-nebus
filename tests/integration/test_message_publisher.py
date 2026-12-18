import json
import uuid
from collections.abc import AsyncIterator

import pytest
from aio_pika import DeliveryMode
from aio_pika.abc import AbstractChannel, AbstractQueue
from dishka import AsyncContainer

from src.application.errors import BrokerError
from src.application.publisher import MessagePublisher


@pytest.fixture
async def queue(amqp_channel: AbstractChannel) -> AsyncIterator[AbstractQueue]:
    queue = await amqp_channel.declare_queue(f"test.{uuid.uuid4()}", durable=True)
    yield queue
    await queue.delete()


async def test_publishes_persistent_json_message(
    container: AsyncContainer, queue: AbstractQueue
) -> None:
    publisher = await container.get(MessagePublisher)

    await publisher.publish(queue.name, {"payment_id": "abc", "amount": 1})

    message = await queue.get(timeout=5)
    assert json.loads(message.body) == {"payment_id": "abc", "amount": 1}
    assert message.content_type == "application/json"
    assert message.delivery_mode is DeliveryMode.PERSISTENT


async def test_raises_broker_error_when_queue_does_not_exist(
    container: AsyncContainer,
) -> None:
    publisher = await container.get(MessagePublisher)

    with pytest.raises(BrokerError):
        await publisher.publish(f"missing.{uuid.uuid4()}", {"payment_id": "abc"})

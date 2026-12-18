from faststream.rabbit import ExchangeType, RabbitBroker, RabbitExchange, RabbitQueue

from src.settings import BrokerSettings


def payments_new_queue(settings: BrokerSettings) -> RabbitQueue:
    """Описывает очередь новых платежей с dead letter exchange.

    Args:
        settings: Настройки RabbitMQ.

    Returns:
        Очередь новых платежей.
    """
    return RabbitQueue(
        settings.payments_new_queue,
        durable=True,
        arguments={
            "x-dead-letter-exchange": settings.dead_letter_exchange,
            "x-dead-letter-routing-key": settings.payments_dead_letter_queue,
        },
    )


async def declare_dead_letter_queue(
    broker: RabbitBroker, settings: BrokerSettings
) -> None:
    """Подключается к брокеру и объявляет dead letter exchange и очередь.

    Args:
        broker: Брокер FastStream.
        settings: Настройки RabbitMQ.
    """
    await broker.connect()
    exchange = await broker.declare_exchange(
        RabbitExchange(
            settings.dead_letter_exchange, type=ExchangeType.DIRECT, durable=True
        )
    )
    queue = await broker.declare_queue(
        RabbitQueue(settings.payments_dead_letter_queue, durable=True)
    )
    await queue.bind(exchange, routing_key=settings.payments_dead_letter_queue)

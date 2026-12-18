import logging
from functools import partial

from dishka import AsyncContainer
from dishka_faststream import setup_dishka
from faststream import FastStream
from faststream.rabbit import RabbitBroker
from faststream.rabbit.schemas import Channel

from src.infrastructure.broker.topology import (
    declare_dead_letter_queue,
    payments_new_queue,
)
from src.ioc.broker import BrokerProvider
from src.ioc.container import make_container
from src.ioc.database import DatabaseProvider
from src.ioc.gateway import GatewayProvider
from src.ioc.outbox import OutboxProvider
from src.ioc.payments import PaymentsProvider
from src.ioc.processing import ProcessingProvider
from src.ioc.settings import SettingsProvider
from src.ioc.webhook import WebhookProvider
from src.presentation.amqp.handlers import handle_new_payment
from src.presentation.amqp.outbox import OutboxPublishingTask
from src.settings import BrokerSettings, Settings


def create_broker(settings: BrokerSettings) -> RabbitBroker:
    """Создаёт брокер FastStream.

    Args:
        settings: Настройки RabbitMQ.

    Returns:
        Брокер FastStream.
    """
    return RabbitBroker(settings.url, default_channel=Channel(on_return_raises=True))


def create_consumer_app(
    container: AsyncContainer, broker: RabbitBroker, settings: Settings
) -> FastStream:
    """Создаёт приложение FastStream для обработки платежей.

    Args:
        container: Контейнер зависимостей.
        broker: Брокер FastStream.
        settings: Настройки приложения.

    Returns:
        Приложение FastStream.
    """
    broker.subscriber(payments_new_queue(settings.broker))(handle_new_payment)
    app = FastStream(broker)
    app.on_startup(partial(declare_dead_letter_queue, broker, settings.broker))
    outbox_task = OutboxPublishingTask(container, settings.outbox)
    app.after_startup(outbox_task.start)
    app.on_shutdown(outbox_task.stop)
    setup_dishka(container, app, auto_inject=True, finalize_container=True)
    return app


def create_production_consumer_app() -> FastStream:
    """Создаёт приложение FastStream с настройками из окружения и PostgreSQL.

    Returns:
        Приложение FastStream.
    """
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s - %(message)s"
    )
    settings = Settings()
    broker = create_broker(settings.broker)
    container = make_container(
        SettingsProvider(),
        DatabaseProvider(),
        BrokerProvider(),
        PaymentsProvider(),
        OutboxProvider(),
        GatewayProvider(),
        ProcessingProvider(),
        WebhookProvider(),
        settings=settings,
        broker=broker,
    )
    return create_consumer_app(container, broker, settings)

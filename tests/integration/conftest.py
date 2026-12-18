from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import aio_pika
import pytest
from aio_pika.abc import AbstractChannel
from alembic import command
from alembic.config import Config
from dishka import AsyncContainer
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine
from testcontainers.community.postgres import PostgresContainer
from testcontainers.community.rabbitmq import RabbitMqContainer

from src.consumer import create_broker
from src.ioc.broker import BrokerProvider
from src.ioc.container import make_container
from src.ioc.database import DatabaseProvider
from src.ioc.gateway import GatewayProvider
from src.ioc.outbox import OutboxProvider
from src.ioc.payments import PaymentsProvider
from src.ioc.processing import ProcessingProvider
from src.ioc.settings import SettingsProvider
from src.ioc.webhook import WebhookProvider
from src.settings import (
    ApiSettings,
    BrokerSettings,
    DatabaseSettings,
    Settings,
    WebhookSettings,
)

ALEMBIC_INI = (
    Path(__file__).parents[2]
    / "src"
    / "infrastructure"
    / "db"
    / "alembic"
    / "alembic.ini"
)


@pytest.fixture(scope="session")
def database_settings() -> Iterator[DatabaseSettings]:
    with PostgresContainer("postgres:18-alpine") as postgres:
        yield DatabaseSettings(
            user=postgres.username,
            password=postgres.password,
            name=postgres.dbname,
            host=postgres.get_container_host_ip(),
            port=int(postgres.get_exposed_port(5432)),
        )


@pytest.fixture(scope="session")
def broker_settings() -> Iterator[BrokerSettings]:
    with RabbitMqContainer(
        "rabbitmq:4-alpine", username="test", password="test"
    ) as rabbitmq:
        yield BrokerSettings(
            user=rabbitmq.username,
            password=rabbitmq.password,
            host=rabbitmq.get_container_host_ip(),
            port=int(rabbitmq.get_exposed_port(rabbitmq.port)),
            payments_new_queue="payments.new",
            dead_letter_exchange="payments.dlx",
            payments_dead_letter_queue="payments.new.dlq",
        )


@pytest.fixture(scope="session")
def migrations(database_settings: DatabaseSettings) -> None:
    config = Config(ALEMBIC_INI)
    config.set_main_option("sqlalchemy.url", database_settings.url)
    command.upgrade(config, "head")


@pytest.fixture
async def container(
    database_settings: DatabaseSettings,
    broker_settings: BrokerSettings,
    migrations: None,
) -> AsyncIterator[AsyncContainer]:
    broker = create_broker(broker_settings)
    await broker.start()
    container = make_container(
        SettingsProvider(),
        DatabaseProvider(),
        BrokerProvider(),
        PaymentsProvider(),
        OutboxProvider(),
        GatewayProvider(),
        ProcessingProvider(),
        WebhookProvider(),
        settings=Settings(
            database=database_settings,
            broker=broker_settings,
            api=ApiSettings(key="test-api-key"),
            webhook=WebhookSettings(timeout=0.5),
        ),
        broker=broker,
    )
    yield container
    engine = await container.get(AsyncEngine)
    async with engine.begin() as connection:
        await connection.execute(text("TRUNCATE payments, outbox"))
    await container.close()
    await broker.stop()


@pytest.fixture
async def amqp_channel(
    broker_settings: BrokerSettings,
) -> AsyncIterator[AbstractChannel]:
    async with await aio_pika.connect(broker_settings.url) as connection:
        yield await connection.channel()

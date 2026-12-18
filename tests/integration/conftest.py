from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from dishka import AsyncContainer
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine
from testcontainers.community.postgres import PostgresContainer

from src.ioc.container import make_container
from src.ioc.database import DatabaseProvider
from src.ioc.settings import SettingsProvider
from src.ioc.use_cases import UseCasesProvider
from src.settings import (
    ApiSettings,
    BrokerSettings,
    DatabaseSettings,
    Settings,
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
def migrations(database_settings: DatabaseSettings) -> None:
    config = Config(ALEMBIC_INI)
    config.set_main_option("sqlalchemy.url", database_settings.url)
    command.upgrade(config, "head")


@pytest.fixture
async def container(
    database_settings: DatabaseSettings,
    migrations: None,
) -> AsyncIterator[AsyncContainer]:
    container = make_container(
        SettingsProvider(),
        DatabaseProvider(),
        UseCasesProvider(),
        settings=Settings(
            database=database_settings,
            broker=BrokerSettings(
                user="guest",
                password="guest",
                host="localhost",
                port=5672,
                payments_new_queue="payments.new",
            ),
            api=ApiSettings(key="test-api-key"),
        ),
    )
    yield container
    engine = await container.get(AsyncEngine)
    async with engine.begin() as connection:
        await connection.execute(text("TRUNCATE payments, outbox"))
    await container.close()

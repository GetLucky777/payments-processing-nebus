from collections.abc import AsyncIterator

import pytest
from dishka import AsyncContainer

from src.infrastructure.config import (
    ApiSettings,
    BrokerSettings,
    DatabaseSettings,
    Settings,
)
from src.ioc.container import make_container
from tests.unit.fakes import FakeDatabaseProvider


@pytest.fixture
def settings() -> Settings:
    return Settings(
        database=DatabaseSettings(
            user="test", password="test", name="test", host="localhost", port=5432
        ),
        broker=BrokerSettings(
            user="test",
            password="test",
            host="localhost",
            port=5672,
            payments_new_queue="payments.new",
        ),
        api=ApiSettings(key="test-api-key"),
    )


@pytest.fixture
async def container(settings: Settings) -> AsyncIterator[AsyncContainer]:
    container = make_container(FakeDatabaseProvider(), settings=settings)
    yield container
    await container.close()

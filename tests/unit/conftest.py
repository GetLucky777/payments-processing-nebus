from collections.abc import AsyncIterator

import httpx
import pytest
from dishka import AsyncContainer

from src.app import create_app
from src.ioc.container import make_container
from src.ioc.outbox import OutboxProvider
from src.ioc.payments import PaymentsProvider
from src.ioc.processing import ProcessingProvider
from src.ioc.settings import SettingsProvider
from src.settings import (
    ApiSettings,
    BrokerSettings,
    DatabaseSettings,
    RetrySettings,
    Settings,
)
from tests.unit.fakes import (
    FakeBrokerProvider,
    FakeDatabaseProvider,
    FakeGatewayProvider,
    FakeWebhookProvider,
)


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
            dead_letter_exchange="payments.dlx",
            payments_dead_letter_queue="payments.new.dlq",
        ),
        api=ApiSettings(key="test-api-key"),
        retry=RetrySettings(attempts=3, initial_delay=0),
    )


@pytest.fixture
async def container(settings: Settings) -> AsyncIterator[AsyncContainer]:
    container = make_container(
        SettingsProvider(),
        FakeDatabaseProvider(),
        FakeBrokerProvider(),
        PaymentsProvider(),
        OutboxProvider(),
        FakeGatewayProvider(),
        ProcessingProvider(),
        FakeWebhookProvider(),
        settings=settings,
    )
    yield container
    await container.close()


@pytest.fixture
async def client(
    container: AsyncContainer, settings: Settings
) -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=create_app(container)),
        base_url="http://test",
        headers={"X-API-Key": settings.api.key},
    ) as client:
        yield client

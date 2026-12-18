from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from dishka import AsyncContainer
from dishka.integrations.fastapi import setup_dishka
from fastapi import FastAPI

from src.ioc.container import make_container
from src.ioc.database import DatabaseProvider
from src.ioc.settings import SettingsProvider
from src.ioc.use_cases import UseCasesProvider
from src.presentation.http.errors import setup_error_handlers
from src.presentation.http.routers.payments import router as payments_router
from src.settings import Settings


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None]:
    """Закрывает контейнер зависимостей при остановке приложения.

    Args:
        app: Приложение FastAPI.

    Yields:
        Управление на время работы приложения.
    """
    yield
    await app.state.dishka_container.close()


def create_app(container: AsyncContainer) -> FastAPI:
    """Создаёт приложение FastAPI.

    Args:
        container: Контейнер зависимостей.

    Returns:
        Приложение FastAPI.
    """
    app = FastAPI(title="Payments Processing", lifespan=lifespan)
    app.include_router(payments_router)
    setup_error_handlers(app)
    setup_dishka(container, app)
    return app


def create_production_app() -> FastAPI:
    """Создаёт приложение FastAPI с настройками из окружения и PostgreSQL.

    Returns:
        Приложение FastAPI.
    """
    container = make_container(
        SettingsProvider(),
        DatabaseProvider(),
        UseCasesProvider(),
        settings=Settings(),
    )
    return create_app(container)

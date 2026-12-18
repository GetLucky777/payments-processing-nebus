from collections.abc import AsyncIterator

from dishka import Provider, Scope, provide
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from src.application.uow import UnitOfWork
from src.infrastructure.config import DatabaseSettings
from src.infrastructure.db.uow import SqlAlchemyUnitOfWork


class DatabaseProvider(Provider):
    """Провайдер подключения к PostgreSQL."""

    @provide(scope=Scope.APP)
    async def engine(self, settings: DatabaseSettings) -> AsyncIterator[AsyncEngine]:
        """Создаёт движок SQLAlchemy.

        Args:
            settings: Настройки подключения к PostgreSQL.

        Yields:
            Движок SQLAlchemy.
        """
        engine = create_async_engine(settings.url)
        yield engine
        await engine.dispose()

    @provide(scope=Scope.APP)
    def session_factory(self, engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
        """Создаёт фабрику сессий.

        Args:
            engine: Движок SQLAlchemy.

        Returns:
            Фабрика сессий.
        """
        return async_sessionmaker(engine, expire_on_commit=False)

    @provide(scope=Scope.REQUEST)
    async def session(
        self, session_factory: async_sessionmaker[AsyncSession]
    ) -> AsyncIterator[AsyncSession]:
        """Открывает сессию на время запроса.

        Args:
            session_factory: Фабрика сессий.

        Yields:
            Сессия SQLAlchemy.
        """
        async with session_factory() as session:
            yield session

    @provide(scope=Scope.REQUEST)
    def unit_of_work(self, session: AsyncSession) -> UnitOfWork:
        """Создаёт Unit of Work поверх сессии запроса.

        Args:
            session: Сессия SQLAlchemy.

        Returns:
            Unit of Work.
        """
        return SqlAlchemyUnitOfWork(session)

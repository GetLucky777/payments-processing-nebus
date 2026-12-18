from dishka import Provider, Scope, from_context, provide

from src.infrastructure.config import BrokerSettings, DatabaseSettings, Settings


class SettingsProvider(Provider):
    """Провайдер настроек приложения."""

    settings = from_context(provides=Settings, scope=Scope.APP)

    @provide(scope=Scope.APP)
    def database_settings(self, settings: Settings) -> DatabaseSettings:
        """Отдаёт настройки PostgreSQL.

        Args:
            settings: Настройки приложения.

        Returns:
            Настройки подключения к PostgreSQL.
        """
        return settings.database

    @provide(scope=Scope.APP)
    def broker_settings(self, settings: Settings) -> BrokerSettings:
        """Отдаёт настройки RabbitMQ.

        Args:
            settings: Настройки приложения.

        Returns:
            Настройки подключения к RabbitMQ.
        """
        return settings.broker

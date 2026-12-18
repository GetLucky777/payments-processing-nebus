from dishka import Provider, Scope, from_context, provide

from src.settings import (
    ApiSettings,
    BrokerSettings,
    DatabaseSettings,
    OutboxSettings,
    RetrySettings,
    Settings,
    WebhookSettings,
)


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

    @provide(scope=Scope.APP)
    def api_settings(self, settings: Settings) -> ApiSettings:
        """Отдаёт настройки HTTP API.

        Args:
            settings: Настройки приложения.

        Returns:
            Настройки HTTP API.
        """
        return settings.api

    @provide(scope=Scope.APP)
    def outbox_settings(self, settings: Settings) -> OutboxSettings:
        """Отдаёт настройки публикации outbox.

        Args:
            settings: Настройки приложения.

        Returns:
            Настройки публикации outbox.
        """
        return settings.outbox

    @provide(scope=Scope.APP)
    def webhook_settings(self, settings: Settings) -> WebhookSettings:
        """Отдаёт настройки отправки webhook-уведомлений.

        Args:
            settings: Настройки приложения.

        Returns:
            Настройки отправки webhook-уведомлений.
        """
        return settings.webhook

    @provide(scope=Scope.APP)
    def retry_settings(self, settings: Settings) -> RetrySettings:
        """Отдаёт настройки повторной обработки сообщений.

        Args:
            settings: Настройки приложения.

        Returns:
            Настройки повторной обработки сообщений.
        """
        return settings.retry

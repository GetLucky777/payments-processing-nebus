from dishka import Provider, Scope, from_context, provide

from src.infrastructure.config import DatabaseSettings, Settings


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

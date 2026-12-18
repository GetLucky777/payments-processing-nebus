from urllib.parse import quote

from pydantic import BaseModel, Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL


class DatabaseSettings(BaseModel):
    """Настройки подключения к PostgreSQL.

    Attributes:
        user: Пользователь.
        password: Пароль пользователя.
        name: Имя базы данных.
        host: Хост.
        port: Порт.
    """

    user: str
    password: str
    name: str
    host: str
    port: int

    @property
    def url(self) -> str:
        """Собирает строку подключения для драйвера asyncpg.

        Returns:
            Строка подключения вида ``postgresql+asyncpg://user:password@host:port/name``.
        """
        return URL.create(
            drivername="postgresql+asyncpg",
            username=self.user,
            password=self.password,
            host=self.host,
            port=self.port,
            database=self.name,
        ).render_as_string(hide_password=False)


class BrokerSettings(BaseModel):
    """Настройки подключения к RabbitMQ.

    Attributes:
        user: Пользователь.
        password: Пароль пользователя.
        host: Хост.
        port: Порт.
        payments_new_queue: Очередь новых платежей.
        dead_letter_exchange: Exchange для сообщений, которые не удалось обработать.
        payments_dead_letter_queue: Очередь необработанных сообщений о платежах.
    """

    user: str
    password: str
    host: str
    port: int
    payments_new_queue: str
    dead_letter_exchange: str
    payments_dead_letter_queue: str

    @property
    def url(self) -> str:
        """Собирает строку подключения к RabbitMQ.

        Returns:
            Строка подключения AMQP.
        """
        user = quote(self.user, safe="")
        password = quote(self.password, safe="")
        return f"amqp://{user}:{password}@{self.host}:{self.port}/"


class ApiSettings(BaseModel):
    """Настройки HTTP API.

    Attributes:
        key: Статический ключ для заголовка ``X-API-Key``.
    """

    key: str


class OutboxSettings(BaseModel):
    """Настройки публикации outbox.

    Attributes:
        batch_size: Максимальное количество сообщений в пачке.
        poll_interval: Пауза между опросами outbox в секундах.
    """

    batch_size: int = Field(default=100, gt=0)
    poll_interval: float = Field(default=1.0, gt=0)


class WebhookSettings(BaseModel):
    """Настройки отправки webhook-уведомлений.

    Attributes:
        timeout: Таймаут запроса к клиенту в секундах.
    """

    timeout: float = Field(default=10.0, gt=0)


class RetrySettings(BaseModel):
    """Настройки повторной обработки сообщений.

    Attributes:
        attempts: Количество попыток обработки сообщения.
        initial_delay: Задержка перед второй попыткой в секундах, далее удваивается.
    """

    attempts: int = Field(default=3, gt=0)
    initial_delay: float = Field(default=1.0, ge=0)


class Settings(BaseSettings):
    """Все настройки приложения, читаются из переменных окружения и файла ``.env``.

    Вложенные настройки задаются через разделитель ``__``

    Attributes:
        database: Настройки подключения к PostgreSQL.
        broker: Настройки подключения к RabbitMQ.
        api: Настройки HTTP API.
        outbox: Настройки публикации outbox.
        webhook: Настройки отправки webhook-уведомлений.
        retry: Настройки повторной обработки сообщений.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_nested_delimiter="__",
        extra="ignore",
    )

    database: DatabaseSettings
    broker: BrokerSettings
    api: ApiSettings
    outbox: OutboxSettings = Field(default_factory=OutboxSettings)
    webhook: WebhookSettings = Field(default_factory=WebhookSettings)
    retry: RetrySettings = Field(default_factory=RetrySettings)

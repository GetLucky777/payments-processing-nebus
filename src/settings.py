from urllib.parse import quote

from pydantic import BaseModel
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
    """

    user: str
    password: str
    host: str
    port: int
    payments_new_queue: str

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


class Settings(BaseSettings):
    """Все настройки приложения, читаются из переменных окружения и файла ``.env``.

    Вложенные настройки задаются через разделитель ``__``

    Attributes:
        database: Настройки подключения к PostgreSQL.
        broker: Настройки подключения к RabbitMQ.
        api: Настройки HTTP API.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_nested_delimiter="__",
        extra="ignore",
    )

    database: DatabaseSettings
    broker: BrokerSettings
    api: ApiSettings

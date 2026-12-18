import secrets
from typing import Annotated

from dishka.integrations.fastapi import FromDishka, inject
from fastapi import HTTPException, Security, status
from fastapi.security import APIKeyHeader

from src.infrastructure.config import ApiSettings

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


@inject
async def verify_api_key(
    api_key: Annotated[str | None, Security(api_key_header)],
    settings: FromDishka[ApiSettings],
) -> None:
    """Проверяет статический ключ из заголовка ``X-API-Key``.

    Args:
        api_key: Значение заголовка ``X-API-Key``.
        settings: Настройки HTTP API.

    Raises:
        HTTPException: Если ключ не передан или неверный.
    """
    if api_key is None or not secrets.compare_digest(
        api_key.encode(), settings.key.encode()
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid API key"
        )

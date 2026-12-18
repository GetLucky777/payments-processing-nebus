from fastapi import FastAPI, Request, status
from fastapi.responses import JSONResponse

from src.application.errors import DatabaseError, PaymentNotFoundError


async def payment_not_found_handler(request: Request, exc: Exception) -> JSONResponse:
    """Отвечает 404, если платёж не найден.

    Args:
        request: HTTP-запрос.
        exc: Исключение use case'а.

    Returns:
        Ответ с кодом 404.
    """
    return JSONResponse(
        status_code=status.HTTP_404_NOT_FOUND, content={"detail": "Payment not found"}
    )


async def database_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Отвечает 503 при ошибке базы данных.

    Args:
        request: HTTP-запрос.
        exc: Исключение use case'а.

    Returns:
        Ответ с кодом 503.
    """
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": "Service temporarily unavailable"},
    )


def setup_error_handlers(app: FastAPI) -> None:
    """Регистрирует обработчики ошибок приложения.

    Args:
        app: Приложение FastAPI.
    """
    app.add_exception_handler(PaymentNotFoundError, payment_not_found_handler)
    app.add_exception_handler(DatabaseError, database_error_handler)

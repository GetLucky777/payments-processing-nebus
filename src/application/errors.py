class ApplicationError(Exception):
    """Базовая ошибка слоя приложения."""


class DatabaseError(ApplicationError):
    """Ошибка при работе с базой данных."""


class PaymentAlreadyExistsError(ApplicationError):
    """Платёж с таким ключом идемпотентности уже существует."""


class PaymentNotFoundError(ApplicationError):
    """Платёж не найден."""

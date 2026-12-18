class DomainError(Exception):
    """Базовая ошибка доменного слоя."""


class InvalidStatusTransitionError(DomainError):
    """Недопустимая смена статуса платежа."""

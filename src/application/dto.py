from dataclasses import dataclass
from typing import Any

from src.domain.value_objects import Money


@dataclass(frozen=True)
class CreatePaymentDTO:
    """Данные для создания платежа.

    Attributes:
        money: Сумма и валюта платежа.
        description: Описание платежа.
        metadata: Дополнительные данные клиента.
        webhook_url: URL для уведомления о результате обработки.
        idempotency_key: Ключ идемпотентности из заголовка ``Idempotency-Key``.
    """

    money: Money
    description: str
    metadata: dict[str, Any]
    webhook_url: str
    idempotency_key: str

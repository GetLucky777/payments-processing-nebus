import uuid
from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any

from pydantic import BaseModel, Field, HttpUrl, StringConstraints

from src.domain.enums import Currency, PaymentStatus

IdempotencyKey = Annotated[str, StringConstraints(min_length=1, max_length=255)]


class CreatePaymentRequest(BaseModel):
    """Тело запроса на создание платежа.

    Attributes:
        amount: Сумма платежа.
        currency: Валюта платежа.
        description: Описание платежа.
        metadata: Дополнительные данные клиента.
        webhook_url: URL для уведомления о результате обработки.
    """

    amount: Annotated[Decimal, Field(gt=0, max_digits=18, decimal_places=2)]
    currency: Currency
    description: str
    metadata: dict[str, Any]
    webhook_url: HttpUrl


class CreatePaymentResponse(BaseModel):
    """Ответ на создание платежа.

    Attributes:
        payment_id: Идентификатор платежа.
        status: Статус платежа.
        created_at: Дата создания платежа.
    """

    payment_id: uuid.UUID
    status: PaymentStatus
    created_at: datetime


class PaymentResponse(BaseModel):
    """Детальная информация о платеже.

    Attributes:
        payment_id: Идентификатор платежа.
        amount: Сумма платежа.
        currency: Валюта платежа.
        description: Описание платежа.
        metadata: Дополнительные данные клиента.
        status: Статус платежа.
        idempotency_key: Ключ идемпотентности.
        webhook_url: URL для уведомления о результате обработки.
        created_at: Дата создания платежа.
        processed_at: Дата обработки платежа.
    """

    payment_id: uuid.UUID
    amount: Decimal
    currency: Currency
    description: str
    metadata: dict[str, Any]
    status: PaymentStatus
    idempotency_key: str
    webhook_url: str
    created_at: datetime
    processed_at: datetime | None

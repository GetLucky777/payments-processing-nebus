import uuid
from typing import Annotated

from dishka.integrations.fastapi import DishkaRoute, FromDishka
from fastapi import APIRouter, Depends, Header, status

from src.application.dto import CreatePaymentDTO
from src.application.use_cases.create_payment import CreatePayment
from src.application.use_cases.get_payment import GetPayment
from src.domain.value_objects import Money
from src.presentation.http.auth import verify_api_key
from src.presentation.http.schemas import (
    CreatePaymentRequest,
    CreatePaymentResponse,
    IdempotencyKey,
    PaymentResponse,
)

router = APIRouter(
    prefix="/api/v1/payments",
    tags=["payments"],
    dependencies=[Depends(verify_api_key)],
    route_class=DishkaRoute,
)


@router.post("", status_code=status.HTTP_202_ACCEPTED)
async def create_payment(
    body: CreatePaymentRequest,
    idempotency_key: Annotated[IdempotencyKey, Header(alias="Idempotency-Key")],
    use_case: FromDishka[CreatePayment],
) -> CreatePaymentResponse:
    """Принимает платёж на обработку.

    Args:
        body: Данные платежа.
        idempotency_key: Ключ идемпотентности из заголовка ``Idempotency-Key``.
        use_case: Use case создания платежа.

    Returns:
        Идентификатор, статус и дата создания платежа.
    """
    payment = await use_case.execute(
        CreatePaymentDTO(
            money=Money(amount=body.amount, currency=body.currency),
            description=body.description,
            metadata=body.metadata,
            webhook_url=str(body.webhook_url),
            idempotency_key=idempotency_key,
        )
    )
    return CreatePaymentResponse(
        payment_id=payment.id,
        status=payment.status,
        created_at=payment.created_at,
    )


@router.get("/{payment_id}")
async def get_payment(
    payment_id: uuid.UUID,
    use_case: FromDishka[GetPayment],
) -> PaymentResponse:
    """Возвращает детальную информацию о платеже.

    Args:
        payment_id: Идентификатор платежа.
        use_case: Use case получения платежа.

    Returns:
        Детальная информация о платеже.
    """
    payment = await use_case.execute(payment_id)
    return PaymentResponse(
        payment_id=payment.id,
        amount=payment.money.amount,
        currency=payment.money.currency,
        description=payment.description,
        metadata=payment.metadata,
        status=payment.status,
        idempotency_key=payment.idempotency_key,
        webhook_url=payment.webhook_url,
        created_at=payment.created_at,
        processed_at=payment.processed_at,
    )

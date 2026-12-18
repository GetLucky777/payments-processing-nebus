import logging
import uuid

from dishka_faststream import FromDishka
from faststream import Logger
from tenacity import (
    AsyncRetrying,
    before_sleep_log,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from src.application.errors import DatabaseError, WebhookError
from src.application.use_cases.process_payment import ProcessPayment
from src.application.use_cases.send_payment_webhook import SendPaymentWebhook
from src.presentation.amqp.schemas import NewPaymentMessage
from src.settings import RetrySettings


async def handle_new_payment(
    message: NewPaymentMessage,
    process_payment: FromDishka[ProcessPayment],
    send_webhook: FromDishka[SendPaymentWebhook],
    retry: FromDishka[RetrySettings],
    logger: Logger,
) -> None:
    """Обрабатывает платёж и уведомляет клиента, повторяя при временных ошибках.

    Args:
        message: Сообщение о новом платеже.
        process_payment: Use case обработки платежа.
        send_webhook: Use case отправки webhook.
        retry: Настройки повторной обработки.
        logger: Логгер FastStream.

    Raises:
        DatabaseError: Если база недоступна после всех попыток.
        WebhookError: Если клиент не принял webhook после всех попыток.
    """
    retrying = AsyncRetrying(
        stop=stop_after_attempt(retry.attempts),
        wait=wait_exponential(multiplier=retry.initial_delay),
        retry=retry_if_exception_type((DatabaseError, WebhookError)),
        before_sleep=before_sleep_log(logger, logging.WARNING),
        reraise=True,
        name=f"payment {message.payment_id}",
    )
    async for attempt in retrying:
        with attempt:
            await _process(message.payment_id, process_payment, send_webhook, logger)


async def _process(
    payment_id: uuid.UUID,
    process_payment: ProcessPayment,
    send_webhook: SendPaymentWebhook,
    logger: logging.Logger,
) -> None:
    """Проводит платёж и отправляет webhook о результате.

    Args:
        payment_id: Идентификатор платежа.
        process_payment: Use case обработки платежа.
        send_webhook: Use case отправки webhook.
        logger: Логгер.
    """
    payment = await process_payment.execute(payment_id)
    if payment is None:
        logger.info("Платёж %s уже обработан", payment_id)
    else:
        logger.info("Платёж %s обработан со статусом %s", payment.id, payment.status)
    if await send_webhook.execute(payment_id):
        logger.info("Webhook по платежу %s отправлен", payment_id)

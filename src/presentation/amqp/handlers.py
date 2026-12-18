from dishka_faststream import FromDishka
from faststream import Logger

from src.application.use_cases.process_payment import ProcessPayment
from src.presentation.amqp.schemas import NewPaymentMessage


async def handle_new_payment(
    message: NewPaymentMessage,
    use_case: FromDishka[ProcessPayment],
    logger: Logger,
) -> None:
    """Обрабатывает сообщение о новом платеже.

    Args:
        message: Сообщение о новом платеже.
        use_case: Use case обработки платежа.
        logger: Логгер FastStream.
    """
    payment = await use_case.execute(message.payment_id)
    if payment is None:
        logger.info("Платёж %s уже обработан, пропускаем", message.payment_id)
        return
    logger.info("Платёж %s обработан со статусом %s", payment.id, payment.status)

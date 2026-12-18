from faststream import Logger

from src.presentation.amqp.schemas import NewPaymentMessage


async def handle_new_payment(message: NewPaymentMessage, logger: Logger) -> None:
    """Обрабатывает сообщение о новом платеже.

    Args:
        message: Сообщение о новом платеже.
        logger: Логгер FastStream.
    """
    logger.info("Получен новый платёж %s", message.payment_id)

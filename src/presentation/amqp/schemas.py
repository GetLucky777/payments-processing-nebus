import uuid

from pydantic import BaseModel


class NewPaymentMessage(BaseModel):
    """Сообщение о новом платеже.

    Attributes:
        payment_id: Идентификатор платежа.
    """

    payment_id: uuid.UUID

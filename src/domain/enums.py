from enum import StrEnum


class Currency(StrEnum):
    """Валюта платежа.

    Attributes:
        RUB: Российский рубль.
        USD: Доллар США.
        EUR: Евро.
    """

    RUB = "RUB"
    USD = "USD"
    EUR = "EUR"


class PaymentStatus(StrEnum):
    """Статус платежа.

    Attributes:
        PENDING: Платёж создан и ожидает обработки.
        SUCCEEDED: Платёж успешно обработан.
        FAILED: Платёж отклонён платёжным шлюзом.
    """

    PENDING = "pending"
    SUCCEEDED = "succeeded"
    FAILED = "failed"

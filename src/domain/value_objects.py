from dataclasses import dataclass
from decimal import Decimal

from src.domain.enums import Currency


@dataclass(frozen=True, slots=True)
class Money:
    """Денежная сумма в конкретной валюте.

    Attributes:
        amount: Сумма.
        currency: Валюта суммы.
    """

    amount: Decimal
    currency: Currency

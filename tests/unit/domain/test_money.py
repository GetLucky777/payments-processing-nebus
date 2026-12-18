from decimal import Decimal

from src.domain.enums import Currency
from src.domain.value_objects import Money


def test_money_is_value_object() -> None:
    assert Money(Decimal("10.00"), Currency.RUB) == Money(Decimal("10"), Currency.RUB)
    assert Money(Decimal("10"), Currency.RUB) != Money(Decimal("10"), Currency.USD)

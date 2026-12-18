import asyncio
import random

import pytest

from src.infrastructure.gateway import EmulatedPaymentGateway
from tests.factories import PaymentFactory


@pytest.fixture
def delays(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    recorded: list[float] = []

    async def _sleep(delay: float) -> None:
        recorded.append(delay)

    monkeypatch.setattr(asyncio, "sleep", _sleep)
    return recorded


async def test_waits_between_min_and_max_delay(delays: list[float]) -> None:
    gateway = EmulatedPaymentGateway(min_delay=2, max_delay=5, rng=random.Random(1))

    for _ in range(100):
        await gateway.charge(PaymentFactory.build())

    assert len(delays) == 100
    assert all(2 <= delay <= 5 for delay in delays)
    assert max(delays) - min(delays) > 2


async def test_succeeds_with_given_rate(delays: list[float]) -> None:
    gateway = EmulatedPaymentGateway(success_rate=0.9, rng=random.Random(1))

    results = [await gateway.charge(PaymentFactory.build()) for _ in range(1000)]

    assert 850 <= sum(results) <= 950


@pytest.mark.parametrize(("success_rate", "expected"), [(1.0, True), (0.0, False)])
async def test_result_follows_success_rate_bounds(
    delays: list[float], success_rate: float, expected: bool
) -> None:
    gateway = EmulatedPaymentGateway(success_rate=success_rate)

    results = {await gateway.charge(PaymentFactory.build()) for _ in range(100)}

    assert results == {expected}

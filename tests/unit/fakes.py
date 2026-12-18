import copy
import uuid
from collections.abc import Callable, Sequence
from datetime import datetime
from types import TracebackType
from typing import Any, Self

from dishka import Provider, Scope, alias, provide

from src.application.errors import (
    BrokerError,
    PaymentAlreadyExistsError,
    WebhookError,
)
from src.application.gateway import PaymentGateway
from src.application.outbox import OutboxMessage
from src.application.publisher import MessagePublisher
from src.application.repository.outbox import OutboxRepository
from src.application.repository.payment import PaymentRepository
from src.application.uow import UnitOfWork
from src.application.webhook import WebhookSender
from src.domain.entities import Payment


class FakePaymentRepository(PaymentRepository):
    def __init__(self) -> None:
        self.committed: dict[uuid.UUID, Payment] = {}
        self.pending: dict[uuid.UUID, Payment] = {}

    async def add(self, payment: Payment) -> None:
        self.pending[payment.id] = payment

    async def update(self, payment: Payment) -> None:
        self.pending[payment.id] = payment

    async def get_by_ident(self, ident: uuid.UUID) -> Payment | None:
        payment = {**self.committed, **self.pending}.get(ident)
        return copy.copy(payment)

    async def get_by_ident_for_update(self, ident: uuid.UUID) -> Payment | None:
        return await self.get_by_ident(ident)

    async def get_by_idempotency_key(self, idempotency_key: str) -> Payment | None:
        payments = {**self.committed, **self.pending}.values()
        return next((p for p in payments if p.idempotency_key == idempotency_key), None)


class FakeOutboxRepository(OutboxRepository):
    def __init__(self) -> None:
        self.committed: list[OutboxMessage] = []
        self.pending: list[OutboxMessage] = []
        self.pending_published: dict[uuid.UUID, datetime] = {}

    async def add(self, message: OutboxMessage) -> None:
        self.pending.append(message)

    async def get_unpublished(self, limit: int) -> list[OutboxMessage]:
        messages = [m for m in self.committed + self.pending if m.published_at is None]
        return sorted(messages, key=lambda m: m.created_at)[:limit]

    async def mark_published(self, idents: Sequence[uuid.UUID], now: datetime) -> None:
        self.pending_published.update(dict.fromkeys(idents, now))


class FakeUnitOfWork(UnitOfWork):
    def __init__(
        self, payments: FakePaymentRepository, outbox: FakeOutboxRepository
    ) -> None:
        self.payments = payments
        self.outbox = outbox
        self._payments = payments
        self._outbox = outbox
        self.before_commit: Callable[[], None] | None = None
        self.in_transaction = False

    async def __aenter__(self) -> Self:
        self.in_transaction = True
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.in_transaction = False
        await self.rollback()

    async def commit(self) -> None:
        try:
            if self.before_commit is not None:
                self.before_commit()
            if any(
                pending.idempotency_key == committed.idempotency_key
                and pending.id != committed.id
                for pending in self._payments.pending.values()
                for committed in self._payments.committed.values()
            ):
                raise PaymentAlreadyExistsError
        except Exception:
            await self.rollback()
            raise
        self._payments.committed.update(self._payments.pending)
        self._outbox.committed.extend(self._outbox.pending)
        for message in self._outbox.committed:
            if message.ident in self._outbox.pending_published:
                message.published_at = self._outbox.pending_published[message.ident]
        await self.rollback()

    async def rollback(self) -> None:
        self._payments.pending.clear()
        self._outbox.pending.clear()
        self._outbox.pending_published.clear()


class FakeMessagePublisher(MessagePublisher):
    def __init__(self) -> None:
        self.published: list[tuple[str, dict[str, Any]]] = []
        self.fail_after: int | None = None

    async def publish(self, queue_name: str, payload: dict[str, Any]) -> None:
        if self.fail_after is not None and len(self.published) >= self.fail_after:
            raise BrokerError
        self.published.append((queue_name, payload))


class FakePaymentGateway(PaymentGateway):
    def __init__(self) -> None:
        self.succeeds = True
        self.charged: list[Payment] = []
        self.on_charge: Callable[[], None] | None = None

    async def charge(self, payment: Payment) -> bool:
        self.charged.append(payment)
        if self.on_charge is not None:
            self.on_charge()
        return self.succeeds


class FakeWebhookSender(WebhookSender):
    def __init__(self) -> None:
        self.sent: list[tuple[str, dict[str, Any]]] = []
        self.failures = 0
        self.calls = 0

    async def send(self, url: str, payload: dict[str, Any]) -> None:
        self.calls += 1
        if self.calls <= self.failures:
            raise WebhookError
        self.sent.append((url, payload))


class FakeDatabaseProvider(Provider):
    fake_payments = provide(FakePaymentRepository, scope=Scope.APP)
    payments = alias(source=FakePaymentRepository, provides=PaymentRepository)
    fake_outbox = provide(FakeOutboxRepository, scope=Scope.APP)
    outbox = alias(source=FakeOutboxRepository, provides=OutboxRepository)
    fake_unit_of_work = provide(FakeUnitOfWork, scope=Scope.REQUEST)
    unit_of_work = alias(source=FakeUnitOfWork, provides=UnitOfWork)


class FakeBrokerProvider(Provider):
    fake_publisher = provide(FakeMessagePublisher, scope=Scope.APP)
    publisher = alias(source=FakeMessagePublisher, provides=MessagePublisher)


class FakeGatewayProvider(Provider):
    fake_gateway = provide(FakePaymentGateway, scope=Scope.APP)
    gateway = alias(source=FakePaymentGateway, provides=PaymentGateway)


class FakeWebhookProvider(Provider):
    fake_sender = provide(FakeWebhookSender, scope=Scope.APP)
    sender = alias(source=FakeWebhookSender, provides=WebhookSender)

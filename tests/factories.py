import uuid
from datetime import UTC

from faker import Faker
from polyfactory import Use
from polyfactory.factories import DataclassFactory

from src.application.dto import CreatePaymentDTO
from src.application.outbox import OutboxMessage
from src.domain.entities import Payment
from src.domain.enums import PaymentStatus
from src.domain.value_objects import Money

faker = Faker()


class MoneyFactory(DataclassFactory[Money]):
    amount = Use(faker.pydecimal, left_digits=8, right_digits=2, positive=True)


class PaymentFactory(DataclassFactory[Payment]):
    id = Use(uuid.uuid7)
    money = Use(MoneyFactory.build)
    metadata = Use(faker.pydict, value_types=[str, int])
    idempotency_key = Use(lambda: str(uuid.uuid4()))
    webhook_url = Use(faker.url)
    status = PaymentStatus.PENDING
    created_at = Use(faker.date_time, tzinfo=UTC)
    processed_at = None


class OutboxMessageFactory(DataclassFactory[OutboxMessage]):
    ident = Use(uuid.uuid7)
    payload = Use(faker.pydict, value_types=[str, int])
    created_at = Use(faker.date_time, tzinfo=UTC)
    published_at = None


class CreatePaymentDTOFactory(DataclassFactory[CreatePaymentDTO]):
    money = Use(MoneyFactory.build)
    metadata = Use(faker.pydict, value_types=[str, int])
    webhook_url = Use(faker.url)
    idempotency_key = Use(lambda: str(uuid.uuid4()))

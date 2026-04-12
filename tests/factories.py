import uuid
from datetime import UTC, datetime
from decimal import Decimal

import factory

from payment_service.domain.enums import CurrencyCode, EventType, PaymentStatus
from payment_service.domain.models import OutboxEvent, Payment, WebhookDelivery


class PaymentFactory(factory.Factory):
    class Meta:
        model = Payment

    id = factory.LazyFunction(uuid.uuid4)
    idempotency_key = factory.LazyFunction(lambda: str(uuid.uuid4()))
    amount = Decimal('100.00')
    currency = CurrencyCode.USD
    description = factory.Faker('sentence')
    webhook_url = factory.LazyAttribute(lambda _: f'https://example.com/webhook/{uuid.uuid4()}')
    status = PaymentStatus.PENDING
    meta_data = None


class OutboxEventFactory(factory.Factory):
    class Meta:
        model = OutboxEvent

    id = factory.LazyFunction(uuid.uuid4)
    aggregate_id = factory.LazyFunction(uuid.uuid4)
    event_type = EventType.PAYMENT_CREATED
    payload = factory.LazyFunction(lambda: {'payment_id': str(uuid.uuid4())})
    published = False


class WebhookDeliveryFactory(factory.Factory):
    class Meta:
        model = WebhookDelivery

    id = factory.LazyFunction(uuid.uuid4)
    webhook_url = factory.LazyAttribute(lambda _: f'https://example.com/webhook/{uuid.uuid4()}')
    event_id = factory.LazyFunction(uuid.uuid4)
    attempt_number = 0
    response_status = None
    response_body = None
    duration_ms = 0
    delivered_at = factory.LazyFunction(lambda: datetime.now(UTC))
    success = False

import uuid
from datetime import UTC, datetime
from decimal import Decimal

from payment_service.domain.enums import CurrencyCode, EventType, PaymentStatus
from payment_service.domain.models import OutboxEvent, Payment, WebhookDelivery
from tests.factories import (
    OutboxEventFactory,
    PaymentFactory,
    WebhookDeliveryFactory,
)


def test_payment_has_expected_fields():
    # Arrange / Act
    payment = PaymentFactory()

    # Assert
    assert isinstance(payment.id, uuid.UUID)
    assert payment.status == PaymentStatus.PENDING
    assert payment.currency == CurrencyCode.USD
    assert payment.amount == Decimal('100.00')
    assert payment.meta_data is None


def test_outbox_event_published_default_false():
    # Arrange / Act
    event = OutboxEventFactory()

    # Assert
    assert event.published is False
    assert event.published_at is None


def test_outbox_event_has_aggregate_id():
    # Arrange
    payment_id = uuid.uuid4()

    # Act
    event = OutboxEventFactory(aggregate_id=payment_id)

    # Assert
    assert event.aggregate_id == payment_id


def test_webhook_delivery_default_state():
    # Arrange / Act
    delivery = WebhookDeliveryFactory()

    # Assert
    assert delivery.attempt_number == 0
    assert delivery.success is False
    assert delivery.response_status is None
    assert delivery.duration_ms == 0


def test_payment_factory_produces_unique_idempotency_keys():
    # Arrange / Act
    p1 = PaymentFactory()
    p2 = PaymentFactory()

    # Assert
    assert p1.idempotency_key != p2.idempotency_key


def test_payment_fields_are_overridable():
    # Arrange / Act
    payment = PaymentFactory(
        amount=Decimal('999.99'),
        currency=CurrencyCode.EUR,
        status=PaymentStatus.SUCCEEDED,
    )

    # Assert
    assert payment.amount == Decimal('999.99')
    assert payment.currency == CurrencyCode.EUR
    assert payment.status == PaymentStatus.SUCCEEDED

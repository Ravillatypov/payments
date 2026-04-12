import uuid
from decimal import Decimal

import pytest
from sqlalchemy import select

from payment_service.domain.enums import CurrencyCode, EventType, PaymentStatus
from payment_service.domain.models import OutboxEvent
from payment_service.infrastructure.repositories.outbox_event import (
    OutboxEventRepository,
)
from payment_service.infrastructure.repositories.payment import (
    PaymentRepository,
)
from payment_service.services.payment import PaymentService


@pytest.fixture
def svc(session):
    return PaymentService(
        payments=PaymentRepository(session),
        outbox=OutboxEventRepository(session),
    )


@pytest.fixture
def payment_data(faker):
    return {
        'idempotency_key': str(uuid.uuid4()),
        'amount': Decimal('150.00'),
        'currency': CurrencyCode.USD,
        'description': faker.sentence(),
        'webhook_url': f'https://example.com/webhook/{uuid.uuid4()}',
        'meta_data': None,
    }


async def test_create_payment_returns_payment(svc, payment_data):
    # Act
    result = await svc.create_payment(**payment_data)

    # Assert
    assert result.id is not None
    assert result.status == PaymentStatus.PENDING
    assert result.amount == payment_data['amount']
    assert result.currency == payment_data['currency']


async def test_create_payment_creates_outbox_event(svc, session, payment_data):
    # Act
    payment = await svc.create_payment(**payment_data)

    # Assert
    events = (await session.execute(select(OutboxEvent).where(OutboxEvent.aggregate_id == payment.id))).scalars().all()
    assert len(events) == 1
    assert events[0].event_type == EventType.PAYMENT_CREATED


async def test_create_payment_outbox_event_payload_fields(svc, session, payment_data):
    # Act
    payment = await svc.create_payment(**payment_data)

    # Assert
    event = (await session.execute(select(OutboxEvent).where(OutboxEvent.aggregate_id == payment.id))).scalar_one()
    assert event.payload['payment_id'] == str(payment.id)
    assert event.payload['webhook_url'] == payment_data['webhook_url']
    assert event.payload['amount'] == str(payment_data['amount'])
    assert event.payload['currency'] == payment_data['currency']


async def test_create_payment_idempotency_returns_same_id(svc, payment_data):
    # Act
    first = await svc.create_payment(**payment_data)
    second = await svc.create_payment(**payment_data)

    # Assert
    assert first.id == second.id


async def test_create_payment_idempotency_no_duplicate_outbox(svc, session, payment_data):
    # Act
    payment = await svc.create_payment(**payment_data)
    await svc.create_payment(**payment_data)

    # Assert
    events = (await session.execute(select(OutboxEvent).where(OutboxEvent.aggregate_id == payment.id))).scalars().all()
    assert len(events) == 1


@pytest.mark.parametrize('currency', list(CurrencyCode))
async def test_create_payment_all_currencies(svc, faker, currency):
    # Arrange
    data = {
        'idempotency_key': str(uuid.uuid4()),
        'amount': Decimal('50.00'),
        'currency': currency,
        'description': faker.sentence(),
        'webhook_url': 'https://example.com/wh',
    }

    # Act
    result = await svc.create_payment(**data)

    # Assert
    assert result.currency == currency


async def test_get_payment_found(svc, session, payment_data):
    # Arrange
    created = await svc.create_payment(**payment_data)

    # Act
    result = await svc.get_payment(created.id)

    # Assert
    assert result is not None
    assert result.id == created.id


async def test_get_payment_not_found_returns_none(svc):
    # Act
    result = await svc.get_payment(uuid.uuid4())

    # Assert
    assert result is None

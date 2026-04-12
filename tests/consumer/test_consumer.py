import uuid
from unittest.mock import AsyncMock

import pytest
from sqlalchemy import select

from payment_service.consumer import PaymentMessage, handle_dlq, handle_payment
from payment_service.domain.enums import PaymentStatus
from payment_service.domain.models import WebhookDelivery
from payment_service.infrastructure.database import AsyncSessionFactory
from tests.factories import PaymentFactory


@pytest.fixture
async def payment_in_db(session):
    payment = PaymentFactory(status=PaymentStatus.PENDING)
    session.add(payment)
    await session.flush()
    return payment


def _make_msg(payment) -> PaymentMessage:
    return PaymentMessage(
        payment_id=str(payment.id),
        amount=str(payment.amount),
        currency=payment.currency,
        webhook_url=payment.webhook_url,
    )


async def test_handle_payment_success_updates_status_to_succeeded(mocker, session, payment_in_db):
    # Arrange
    mocker.patch('payment_service.consumer.AsyncSessionFactory', return_value=_ctx(session))
    mocker.patch('payment_service.consumer.asyncio.sleep', new_callable=AsyncMock)
    mocker.patch('payment_service.consumer.random.random', return_value=0.0)  # 0.0 < 0.9 → success

    # Act
    await handle_payment(_make_msg(payment_in_db))

    # Assert
    await session.refresh(payment_in_db)
    assert payment_in_db.status == PaymentStatus.SUCCEEDED


async def test_handle_payment_failure_updates_status_to_failed(mocker, session, payment_in_db):
    # Arrange
    mocker.patch('payment_service.consumer.AsyncSessionFactory', return_value=_ctx(session))
    mocker.patch('payment_service.consumer.asyncio.sleep', new_callable=AsyncMock)
    mocker.patch('payment_service.consumer.random.random', return_value=1.0)  # 1.0 >= 0.9 → fail

    # Act
    await handle_payment(_make_msg(payment_in_db))

    # Assert
    await session.refresh(payment_in_db)
    assert payment_in_db.status == PaymentStatus.FAILED


async def test_handle_payment_creates_webhook_delivery(mocker, session, payment_in_db):
    # Arrange
    mocker.patch('payment_service.consumer.AsyncSessionFactory', return_value=_ctx(session))
    mocker.patch('payment_service.consumer.asyncio.sleep', new_callable=AsyncMock)
    mocker.patch('payment_service.consumer.random.random', return_value=0.0)

    # Act
    await handle_payment(_make_msg(payment_in_db))

    # Assert
    deliveries = (
        (await session.execute(select(WebhookDelivery).where(WebhookDelivery.event_id == payment_in_db.id)))
        .scalars()
        .all()
    )
    assert len(deliveries) == 1
    assert deliveries[0].success is False
    assert deliveries[0].attempt_number == 0


@pytest.mark.parametrize('initial_status', [PaymentStatus.SUCCEEDED, PaymentStatus.FAILED])
async def test_handle_payment_skips_non_pending(mocker, session, initial_status):
    # Arrange
    payment = PaymentFactory(status=initial_status)
    session.add(payment)
    await session.flush()

    mocker.patch('payment_service.consumer.AsyncSessionFactory', return_value=_ctx(session))
    sleep_mock = mocker.patch('payment_service.consumer.asyncio.sleep', new_callable=AsyncMock)

    # Act
    await handle_payment(_make_msg(payment))

    # Assert — шлюз не вызывался
    sleep_mock.assert_not_called()


async def test_handle_payment_skips_missing_payment(mocker, session):
    # Arrange
    mocker.patch('payment_service.consumer.AsyncSessionFactory', return_value=_ctx(session))
    sleep_mock = mocker.patch('payment_service.consumer.asyncio.sleep', new_callable=AsyncMock)

    msg = PaymentMessage(
        payment_id=str(uuid.uuid4()),
        amount='100.00',
        currency='USD',
        webhook_url='https://example.com/wh',
    )

    # Act — не должно бросить исключение
    await handle_payment(msg)

    # Assert
    sleep_mock.assert_not_called()


async def test_handle_dlq_logs_error(caplog, faker):
    # Arrange
    msg = PaymentMessage(
        payment_id=str(uuid.uuid4()),
        amount='100.00',
        currency='USD',
        webhook_url='https://example.com/wh',
    )

    # Act
    import logging

    with caplog.at_level(logging.ERROR, logger='payment_service.consumer'):
        await handle_dlq(msg)

    # Assert
    assert msg.payment_id in caplog.text


# ── helpers ───────────────────────────────────────────────────────────────────


class _ctx:
    """Позволяет использовать существующую сессию вместо создания новой фабрикой."""

    def __init__(self, session):
        self._session = session

    def __call__(self):
        return self

    async def __aenter__(self):
        return self._session

    async def __aexit__(self, *_):
        pass

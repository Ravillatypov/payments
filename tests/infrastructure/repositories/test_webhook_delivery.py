from datetime import UTC, datetime, timedelta

import pytest

from payment_service.infrastructure.repositories.webhook_delivery import (
    WebhookDeliveryRepository,
)
from tests.factories import WebhookDeliveryFactory


@pytest.fixture
def repo(session):
    return WebhookDeliveryRepository(session)


async def test_create_saves_delivery(repo):
    # Arrange
    delivery = WebhookDeliveryFactory()

    # Act
    result = await repo.create(delivery)

    # Assert
    assert result.id == delivery.id
    assert result.success is False


async def test_get_pending_returns_due_delivery(repo, session):
    # Arrange — attempt=0, delivered_at в прошлом (2^0=1 сек назад уже прошло)
    delivery = WebhookDeliveryFactory(
        attempt_number=0,
        success=False,
        delivered_at=datetime.now(UTC) - timedelta(seconds=5),
    )
    session.add(delivery)
    await session.flush()

    # Act
    result = await repo.get_pending(max_attempts=3)

    # Assert
    assert any(d.id == delivery.id for d in result)


async def test_get_pending_excludes_successful(repo, session):
    # Arrange
    delivery = WebhookDeliveryFactory(
        success=True,
        delivered_at=datetime.now(UTC) - timedelta(seconds=60),
    )
    session.add(delivery)
    await session.flush()

    # Act
    result = await repo.get_pending(max_attempts=3)

    # Assert
    assert all(d.id != delivery.id for d in result)


async def test_get_pending_excludes_max_attempts_reached(repo, session):
    # Arrange
    delivery = WebhookDeliveryFactory(
        attempt_number=3,
        success=False,
        delivered_at=datetime.now(UTC) - timedelta(hours=1),
    )
    session.add(delivery)
    await session.flush()

    # Act
    result = await repo.get_pending(max_attempts=3)

    # Assert
    assert all(d.id != delivery.id for d in result)


async def test_get_pending_excludes_not_yet_due(repo, session):
    # Arrange — attempt=1, backoff=10^1=10 сек, delivered_at=now() → ещё не пора
    delivery = WebhookDeliveryFactory(
        attempt_number=1,
        success=False,
        delivered_at=datetime.now(UTC),
    )
    session.add(delivery)
    await session.flush()

    # Act
    result = await repo.get_pending(max_attempts=3)

    # Assert
    assert all(d.id != delivery.id for d in result)


@pytest.mark.parametrize(
    'success,response_status',
    [
        (True, 200),
        (False, 500),
        (False, None),
    ],
)
async def test_record_attempt_updates_all_fields(repo, session, success, response_status):
    # Arrange
    delivery = WebhookDeliveryFactory(attempt_number=0, success=False)
    session.add(delivery)
    await session.flush()

    # Act
    await repo.record_attempt(
        delivery_id=delivery.id,
        attempt_number=1,
        success=success,
        response_status=response_status,
        response_body='ok' if success else 'error',
        duration_ms=123,
    )
    await session.flush()

    # Assert
    from sqlalchemy import select

    from payment_service.domain.models import WebhookDelivery

    row = (await session.execute(select(WebhookDelivery).where(WebhookDelivery.id == delivery.id))).scalar_one()
    assert row.attempt_number == 1
    assert row.success is success
    assert row.response_status == response_status
    assert row.duration_ms == 123


async def test_record_attempt_updates_delivered_at(repo, session):
    # Arrange
    old_time = datetime.now(UTC) - timedelta(hours=1)
    delivery = WebhookDeliveryFactory(attempt_number=0, delivered_at=old_time)
    session.add(delivery)
    await session.flush()

    # Act
    await repo.record_attempt(
        delivery_id=delivery.id,
        attempt_number=1,
        success=False,
        response_status=None,
        response_body=None,
        duration_ms=0,
    )
    await session.flush()

    # Assert
    from sqlalchemy import select

    from payment_service.domain.models import WebhookDelivery

    row = (await session.execute(select(WebhookDelivery).where(WebhookDelivery.id == delivery.id))).scalar_one()
    assert row.delivered_at > old_time

import uuid
from datetime import UTC, datetime

import pytest

from payment_service.domain.enums import PaymentStatus
from payment_service.infrastructure.repositories.payment import (
    PaymentRepository,
)
from tests.factories import PaymentFactory


@pytest.fixture
def repo(session):
    return PaymentRepository(session)


@pytest.fixture
async def saved_payment(session):
    payment = PaymentFactory()
    session.add(payment)
    await session.flush()
    return payment


async def test_create_returns_payment_with_id(repo):
    # Arrange
    payment = PaymentFactory()

    # Act
    result = await repo.create(payment)

    # Assert
    assert result.id == payment.id
    assert result.status == payment.status


async def test_get_by_id_returns_payment(repo, saved_payment):
    # Act
    result = await repo.get_by_id(saved_payment.id)

    # Assert
    assert result is not None
    assert result.id == saved_payment.id
    assert result.idempotency_key == saved_payment.idempotency_key


async def test_get_by_id_unknown_returns_none(repo):
    # Act
    result = await repo.get_by_id(uuid.uuid4())

    # Assert
    assert result is None


async def test_get_by_idempotency_key_returns_payment(repo, saved_payment):
    # Act
    result = await repo.get_by_idempotency_key(saved_payment.idempotency_key)

    # Assert
    assert result is not None
    assert result.id == saved_payment.id


async def test_get_by_idempotency_key_unknown_returns_none(repo):
    # Act
    result = await repo.get_by_idempotency_key('non-existent-key')

    # Assert
    assert result is None


@pytest.mark.parametrize('new_status', [PaymentStatus.SUCCEEDED, PaymentStatus.FAILED])
async def test_update_status_changes_status(repo, saved_payment, new_status):
    # Act
    await repo.update_status(saved_payment.id, new_status)
    result = await repo.get_by_id(saved_payment.id)

    # Assert
    assert result.status == new_status


async def test_update_status_sets_updated_at(repo, saved_payment):
    # Arrange
    assert saved_payment.updated_at is None

    # Act
    await repo.update_status(saved_payment.id, PaymentStatus.SUCCEEDED)
    result = await repo.get_by_id(saved_payment.id)

    # Assert
    assert result.updated_at is not None


async def test_update_status_with_processed_at(repo, saved_payment):
    # Arrange
    processed_at = datetime.now(UTC)

    # Act
    await repo.update_status(saved_payment.id, PaymentStatus.SUCCEEDED, processed_at=processed_at)
    result = await repo.get_by_id(saved_payment.id)

    # Assert
    assert result.processed_at is not None


async def test_update_status_without_processed_at_leaves_it_none(repo, saved_payment):
    # Act
    await repo.update_status(saved_payment.id, PaymentStatus.FAILED)
    result = await repo.get_by_id(saved_payment.id)

    # Assert
    assert result.processed_at is None

"""Tests for outbox_publisher_loop / _process_unpublished."""
import asyncio
from unittest.mock import patch

import pytest
from sqlalchemy import select

import payment_service.infrastructure.outbox as outbox_module
from payment_service.domain.models import OutboxEvent
from payment_service.infrastructure.outbox import (
    _process_unpublished,
    outbox_publisher_loop,
)
from tests.factories import OutboxEventFactory


class _MockBroker:
    """Capture publish calls without connecting to RabbitMQ."""

    def __init__(self):
        self.published: list[tuple] = []

    async def publish(self, payload, *, exchange, routing_key):
        self.published.append((payload, routing_key))


@pytest.fixture
def mock_broker():
    broker = _MockBroker()
    with patch('payment_service.infrastructure.outbox.broker', broker):
        yield broker


@pytest.fixture
def mock_get_session(session):
    """Replace session_context so _process_unpublished uses the test session."""

    class _Ctx:
        def __call__(self):
            return self

        async def __aenter__(self):
            return session

        async def __aexit__(self, *_):
            pass

    ctx = _Ctx()
    with patch('payment_service.infrastructure.outbox.get_session', ctx):
        yield ctx


async def test_process_unpublished_publishes_events(session, mock_broker, mock_get_session):
    # Arrange
    event = OutboxEventFactory(published=False)
    session.add(event)
    await session.flush()

    # Act
    await _process_unpublished()

    # Assert
    assert len(mock_broker.published) == 1
    payload, _ = mock_broker.published[0]
    assert payload == event.payload


async def test_process_unpublished_marks_events_published(session, mock_broker, mock_get_session):
    # Arrange
    event = OutboxEventFactory(published=False)
    session.add(event)
    await session.flush()

    # Act
    await _process_unpublished()
    await session.flush()

    # Assert
    row = (await session.execute(select(OutboxEvent).where(OutboxEvent.id == event.id))).scalar_one()
    assert row.published is True


async def test_process_unpublished_skips_already_published(session, mock_broker, mock_get_session):
    # Arrange
    event = OutboxEventFactory(published=True)
    session.add(event)
    await session.flush()

    # Act
    await _process_unpublished()

    # Assert — nothing published
    assert len(mock_broker.published) == 0


async def test_process_unpublished_publishes_multiple_events(session, mock_broker, mock_get_session):
    # Arrange
    events = [OutboxEventFactory(published=False) for _ in range(3)]
    for e in events:
        session.add(e)
    await session.flush()

    # Act
    await _process_unpublished()

    # Assert
    assert len(mock_broker.published) == 3


async def test_outbox_publisher_loop_calls_process_once(session, mock_broker, mock_get_session):
    """Loop calls _process_unpublished and propagates CancelledError."""
    event = OutboxEventFactory(published=False)
    session.add(event)
    await session.flush()

    call_count = 0
    original_process = outbox_module._process_unpublished

    async def _patched_process():
        nonlocal call_count
        call_count += 1
        await original_process()
        raise asyncio.CancelledError

    with patch.object(outbox_module, '_process_unpublished', side_effect=_patched_process):
        with pytest.raises(asyncio.CancelledError):
            await outbox_publisher_loop(sleep_interval=0)

    assert call_count == 1
    assert len(mock_broker.published) == 1

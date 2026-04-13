"""Tests for webhook_sender._process_pending and _send_webhook."""
import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import httpx
import pytest
import respx

from payment_service.infrastructure.webhook_sender import (
    _process_pending,
    _send_webhook,
)
from tests.factories import PaymentFactory, WebhookDeliveryFactory

# ── helpers ───────────────────────────────────────────────────────────────────


class _Ctx:
    """Substitutes AsyncSessionFactory so _process_pending uses the test session."""

    def __init__(self, session):
        self._session = session

    def __call__(self):
        return self

    async def __aenter__(self):
        return self._session

    async def __aexit__(self, *_):
        pass


@pytest.fixture
def mock_async_session_factory(session):
    ctx = _Ctx(session)
    with patch('payment_service.infrastructure.webhook_sender.get_session', ctx):
        yield ctx


# ── _send_webhook ─────────────────────────────────────────────────────────────


@respx.mock
async def test_send_webhook_success():
    # Arrange
    payment = PaymentFactory()
    url = payment.webhook_url
    respx.post(url).mock(return_value=httpx.Response(200, text='ok'))

    async with httpx.AsyncClient() as client:
        result = await _send_webhook(url, payment, client)

    assert result.success is True
    assert result.response_status == 200
    assert result.response_body == 'ok'


@respx.mock
async def test_send_webhook_server_error_not_success():
    # Arrange
    payment = PaymentFactory()
    url = payment.webhook_url
    respx.post(url).mock(return_value=httpx.Response(500, text='internal error'))

    async with httpx.AsyncClient() as client:
        result = await _send_webhook(url, payment, client)

    assert result.success is False
    assert result.response_status == 500


@respx.mock
async def test_send_webhook_network_error_returns_failure():
    # Arrange
    payment = PaymentFactory()
    url = payment.webhook_url
    respx.post(url).mock(side_effect=httpx.ConnectError('connection refused'))

    async with httpx.AsyncClient() as client:
        result = await _send_webhook(url, payment, client)

    assert result.success is False
    assert result.response_status is None
    assert 'connection refused' in (result.response_body or '')


@respx.mock
async def test_send_webhook_records_duration():
    # Arrange
    payment = PaymentFactory()
    url = payment.webhook_url
    respx.post(url).mock(return_value=httpx.Response(200, text='ok'))

    async with httpx.AsyncClient() as client:
        result = await _send_webhook(url, payment, client)

    assert result.duration_ms >= 0


# ── _process_pending ──────────────────────────────────────────────────────────


@respx.mock
async def test_process_pending_sends_webhook_and_records_attempt(session, mock_async_session_factory):
    # Arrange
    payment = PaymentFactory()
    session.add(payment)
    delivery = WebhookDeliveryFactory(
        event_id=payment.id,
        webhook_url=payment.webhook_url,
        attempt_number=0,
        success=False,
        delivered_at=datetime.now(UTC) - timedelta(seconds=10),
    )
    session.add(delivery)
    await session.flush()

    respx.post(payment.webhook_url).mock(return_value=httpx.Response(200, text='ok'))

    async with httpx.AsyncClient() as client:
        await _process_pending(client)

    # Assert — delivery updated
    from sqlalchemy import select

    from payment_service.domain.models import WebhookDelivery

    row = (await session.execute(select(WebhookDelivery).where(WebhookDelivery.id == delivery.id))).scalar_one()
    assert row.attempt_number == 1
    assert row.success is True
    assert row.response_status == 200


@respx.mock
async def test_process_pending_skips_when_payment_not_found(session, mock_async_session_factory, mocker):
    from unittest.mock import AsyncMock

    from payment_service.infrastructure.repositories.payment import PaymentRepository

    # Arrange — delivery needs a valid FK; we mock get_by_id to simulate payment not found
    payment = PaymentFactory()
    session.add(payment)
    delivery = WebhookDeliveryFactory(
        event_id=payment.id,
        attempt_number=0,
        success=False,
        delivered_at=datetime.now(UTC) - timedelta(seconds=10),
    )
    session.add(delivery)
    await session.flush()

    mocker.patch.object(PaymentRepository, 'get_by_id', new=AsyncMock(return_value=None))

    async with httpx.AsyncClient() as client:
        # Should not raise
        await _process_pending(client)

    # No HTTP calls made
    assert len(respx.calls) == 0


@respx.mock
async def test_process_pending_handles_failed_webhook(session, mock_async_session_factory):
    # Arrange
    payment = PaymentFactory()
    session.add(payment)
    delivery = WebhookDeliveryFactory(
        event_id=payment.id,
        webhook_url=payment.webhook_url,
        attempt_number=0,
        success=False,
        delivered_at=datetime.now(UTC) - timedelta(seconds=10),
    )
    session.add(delivery)
    await session.flush()

    respx.post(payment.webhook_url).mock(return_value=httpx.Response(503, text='service unavailable'))

    async with httpx.AsyncClient() as client:
        await _process_pending(client)

    from sqlalchemy import select

    from payment_service.domain.models import WebhookDelivery

    row = (await session.execute(select(WebhookDelivery).where(WebhookDelivery.id == delivery.id))).scalar_one()
    assert row.attempt_number == 1
    assert row.success is False
    assert row.response_status == 503


# ── webhook_sender_loop ───────────────────────────────────────────────────────


async def test_webhook_sender_loop_calls_process_pending():
    """Loop calls _process_pending on each iteration and handles exceptions."""
    import payment_service.infrastructure.webhook_sender as ws_module

    call_count = 0

    async def _patched_process(client):
        nonlocal call_count
        call_count += 1
        if call_count >= 2:
            raise asyncio.CancelledError

    with patch.object(ws_module, '_process_pending', side_effect=_patched_process):
        with pytest.raises(asyncio.CancelledError):
            await ws_module.webhook_sender_loop(sleep_interval=0)

    assert call_count == 2


async def test_webhook_sender_loop_continues_after_exception():
    """Loop does not crash on unexpected exceptions — logs and continues."""
    import payment_service.infrastructure.webhook_sender as ws_module

    call_count = 0

    async def _patched_process(client):
        nonlocal call_count
        call_count += 1
        if call_count == 1:
            raise RuntimeError('transient error')
        raise asyncio.CancelledError

    with patch.object(ws_module, '_process_pending', side_effect=_patched_process):
        with pytest.raises(asyncio.CancelledError):
            await ws_module.webhook_sender_loop(sleep_interval=0)

    assert call_count == 2

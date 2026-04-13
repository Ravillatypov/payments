import asyncio
import logging
import time
from dataclasses import dataclass

import httpx

from payment_service.config import settings
from payment_service.domain.models import Payment, WebhookDelivery
from payment_service.infrastructure.database import get_session
from payment_service.infrastructure.repositories.payment import (
    PaymentRepository,
)
from payment_service.infrastructure.repositories.webhook_delivery import (
    WebhookDeliveryRepository,
)

logger = logging.getLogger(__name__)


@dataclass
class _DeliveryResult:
    success: bool
    response_status: int | None
    response_body: str | None
    duration_ms: int


async def webhook_sender_loop(sleep_interval: float = 5.0) -> None:
    """Бесконечный цикл: читает pending-записи WebhookDelivery и отправляет HTTP-запросы."""
    logger.info('Webhook sender started (interval=%.1fs)', sleep_interval)
    async with httpx.AsyncClient(timeout=5.0) as client:
        while True:
            try:
                await _process_pending(client)
            except Exception:
                logger.exception('Unexpected error in webhook sender')
            await asyncio.sleep(sleep_interval)


async def _process_pending(client: httpx.AsyncClient) -> None:
    async with get_session() as session:
        delivery_repo = WebhookDeliveryRepository(session)
        payment_repo = PaymentRepository(session)

        pending = await delivery_repo.get_pending(max_attempts=settings.webhook_max_retries)
        for delivery in pending:
            payment = await payment_repo.get_by_id(delivery.event_id)
            if payment is None:
                logger.warning('Payment not found for webhook delivery %s — skipping', delivery.id)
                continue
            await _handle_delivery(delivery_repo, delivery, payment, client)

        await session.commit()


async def _handle_delivery(
    repo: WebhookDeliveryRepository,
    delivery: WebhookDelivery,
    payment: Payment,
    client: httpx.AsyncClient,
) -> None:
    result = await _send_webhook(delivery.webhook_url, payment, client)
    new_attempt = delivery.attempt_number + 1

    await repo.record_attempt(
        delivery_id=delivery.id,
        attempt_number=new_attempt,
        success=result.success,
        response_status=result.response_status,
        response_body=result.response_body,
        duration_ms=result.duration_ms,
    )

    _log_result(result, payment, new_attempt)


async def _send_webhook(url: str, payment: Payment, client: httpx.AsyncClient) -> _DeliveryResult:
    start = time.monotonic()
    try:
        resp = await client.post(
            url,
            json={'payment_id': str(payment.id), 'status': payment.status},
        )
        return _DeliveryResult(
            success=resp.is_success,
            response_status=resp.status_code,
            response_body=resp.text[:1000],
            duration_ms=int((time.monotonic() - start) * 1000),
        )
    except Exception as exc:
        return _DeliveryResult(
            success=False,
            response_status=None,
            response_body=str(exc)[:1000],
            duration_ms=int((time.monotonic() - start) * 1000),
        )


def _log_result(result: _DeliveryResult, payment: Payment, attempt: int) -> None:
    if result.success:
        logger.info(
            'Webhook delivered: payment=%s attempt=%d status=%s',
            payment.id,
            attempt,
            result.response_status,
        )
    elif attempt >= settings.webhook_max_retries:
        logger.error(
            'Webhook permanently failed: payment=%s attempts=%d',
            payment.id,
            attempt,
        )
    else:
        logger.warning(
            'Webhook attempt %d failed: payment=%s status=%s — will retry',
            attempt,
            payment.id,
            result.response_status,
        )

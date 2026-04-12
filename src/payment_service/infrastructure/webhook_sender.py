import asyncio
import logging
import time

import httpx

from payment_service.config import settings
from payment_service.infrastructure.database import AsyncSessionFactory
from payment_service.infrastructure.repositories.payment import PaymentRepository
from payment_service.infrastructure.repositories.webhook_delivery import WebhookDeliveryRepository

logger = logging.getLogger(__name__)


async def webhook_sender_loop(sleep_interval: float = 5.0) -> None:
    """Бесконечный цикл: читает pending-записи WebhookDelivery и отправляет HTTP-запросы."""
    logger.info("Webhook sender started (interval=%.1fs)", sleep_interval)
    while True:
        try:
            await _process_pending()
        except Exception:
            logger.exception("Unexpected error in webhook sender")
        await asyncio.sleep(sleep_interval)


async def _process_pending() -> None:
    async with AsyncSessionFactory() as session:
        delivery_repo = WebhookDeliveryRepository(session)
        payment_repo = PaymentRepository(session)

        pending = await delivery_repo.get_pending(max_attempts=settings.webhook_max_retries)
        if not pending:
            return

        for delivery in pending:
            payment = await payment_repo.get_by_id(delivery.event_id)
            if payment is None:
                logger.warning("Payment not found for webhook delivery %s — skipping", delivery.id)
                continue

            response_status: int | None = None
            response_body: str | None = None
            success = False
            start = time.monotonic()

            try:
                async with httpx.AsyncClient() as client:
                    resp = await client.post(
                        delivery.webhook_url,
                        json={"payment_id": str(payment.id), "status": payment.status},
                        timeout=5.0,
                    )
                response_status = resp.status_code
                response_body = resp.text[:1000]
                success = resp.is_success
            except Exception as exc:
                response_body = str(exc)[:1000]
                logger.warning("Webhook HTTP error for payment %s: %s", payment.id, exc)

            duration_ms = int((time.monotonic() - start) * 1000)
            new_attempt = delivery.attempt_number + 1

            await delivery_repo.record_attempt(
                delivery_id=delivery.id,
                attempt_number=new_attempt,
                success=success,
                response_status=response_status,
                response_body=response_body,
                duration_ms=duration_ms,
            )

            if success:
                logger.info(
                    "Webhook delivered: payment=%s attempt=%d status=%s",
                    payment.id, new_attempt, response_status,
                )
            elif new_attempt >= settings.webhook_max_retries:
                logger.error(
                    "Webhook permanently failed: payment=%s attempts=%d",
                    payment.id, new_attempt,
                )
            else:
                logger.warning(
                    "Webhook attempt %d failed: payment=%s status=%s — will retry",
                    new_attempt, payment.id, response_status,
                )

        await session.commit()

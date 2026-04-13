import asyncio
import random
import uuid
from datetime import UTC, datetime

import structlog
from pydantic import BaseModel

from payment_service.config import settings
from payment_service.domain.enums import PaymentStatus
from payment_service.domain.models import WebhookDelivery
from payment_service.infrastructure.database import get_session
from payment_service.infrastructure.message_queue import (
    broker,
    payments_dlq,
    payments_dlx,
    payments_exchange,
    payments_new_queue,
)
from payment_service.infrastructure.repositories.payment import (
    PaymentRepository,
)
from payment_service.infrastructure.repositories.webhook_delivery import (
    WebhookDeliveryRepository,
)
from payment_service.metrics import payments_processed_total

logger = structlog.get_logger(__name__)


class PaymentMessage(BaseModel):
    payment_id: str
    amount: str
    currency: str
    webhook_url: str


@broker.subscriber(payments_new_queue, exchange=payments_exchange)
async def handle_payment(msg: PaymentMessage) -> None:
    log = logger.bind(payment_id=msg.payment_id)

    # First session: read payment — release connection before gateway call
    async with get_session() as session:
        payment_repo = PaymentRepository(session)
        payment = await payment_repo.get_by_id(uuid.UUID(msg.payment_id))

    if payment is None or payment.status != PaymentStatus.PENDING:
        log.info(
            'skipping_payment',
            reason='not_found_or_already_processed',
            status=payment.status if payment else None,
        )
        return

    log.info('processing_payment', amount=str(payment.amount), currency=payment.currency)

    # Эмуляция внешнего платёжного шлюза (вне сессии БД, чтобы не держать соединение)
    await asyncio.sleep(random.uniform(2, 5))
    success = random.random() < settings.payment_gateway_success_rate

    new_status = PaymentStatus.SUCCEEDED if success else PaymentStatus.FAILED

    # Second session: persist the result atomically
    async with get_session() as session:
        await payment_repo.update_status(payment.id, new_status, processed_at=datetime.now(UTC))
        await WebhookDeliveryRepository(session).create(
            WebhookDelivery(
                webhook_url=payment.webhook_url,
                event_id=payment.id,
                attempt_number=0,
                response_status=None,
                response_body=None,
                duration_ms=0,
                delivered_at=datetime.now(UTC),
                success=False,
            ),
        )

    log.info('payment_processed', new_status=new_status)
    payments_processed_total.labels(status=new_status).inc()


@broker.subscriber(payments_dlq, exchange=payments_dlx)
async def handle_dlq(msg: PaymentMessage) -> None:
    logger.error(
        'payment_dlq',
        payment_id=msg.payment_id,
        webhook_url=msg.webhook_url,
    )

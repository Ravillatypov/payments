import asyncio
import logging
import random
import uuid
from datetime import UTC, datetime

from pydantic import BaseModel

from payment_service.config import settings
from payment_service.domain.enums import PaymentStatus
from payment_service.domain.models import WebhookDelivery
from payment_service.infrastructure.database import AsyncSessionFactory, get_session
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

logger = logging.getLogger(__name__)


class PaymentMessage(BaseModel):
    payment_id: str
    amount: str
    currency: str
    webhook_url: str


@broker.subscriber(payments_new_queue, exchange=payments_exchange)
async def handle_payment(msg: PaymentMessage) -> None:
    async with get_session() as session:
        payment_repo = PaymentRepository(session)
        payment = await payment_repo.get_by_id(uuid.UUID(msg.payment_id))

        if payment is None or payment.status != PaymentStatus.PENDING:
            logger.info('Skipping payment %s: not found or already processed', msg.payment_id)
            return

        # Эмуляция внешнего платёжного шлюза
        await asyncio.sleep(random.uniform(2, 5))
        success = random.random() < settings.payment_gateway_success_rate

        new_status = PaymentStatus.SUCCEEDED if success else PaymentStatus.FAILED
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
        await session.commit()

    logger.info('Payment %s → %s', msg.payment_id, new_status)


@broker.subscriber(payments_dlq, exchange=payments_dlx)
async def handle_dlq(msg: PaymentMessage) -> None:
    logger.error(
        'Payment permanently failed (DLQ): payment_id=%s webhook_url=%s',
        msg.payment_id,
        msg.webhook_url,
    )

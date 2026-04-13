import asyncio

import structlog

from payment_service.config import settings
from payment_service.infrastructure.database import get_session
from payment_service.infrastructure.message_queue import (
    broker,
    payments_exchange,
)
from payment_service.infrastructure.repositories.outbox_event import (
    OutboxEventRepository,
)
from payment_service.metrics import outbox_events_published_total

logger = structlog.get_logger(__name__)


async def outbox_publisher_loop(sleep_interval: float = 1.0) -> None:
    """Бесконечный цикл: читает непубликованные Outbox-события и отправляет их в RabbitMQ."""
    logger.info('outbox_publisher_started', interval=sleep_interval)
    while True:
        try:
            await _process_unpublished()
        except Exception:
            logger.exception('outbox_publisher_error')
        await asyncio.sleep(sleep_interval)


async def _process_unpublished() -> None:
    async with get_session() as session:
        repo = OutboxEventRepository(session)
        events = await repo.get_unpublished(limit=100)
        for event in events:
            log = logger.bind(event_id=str(event.id), aggregate_id=str(event.aggregate_id))
            await broker.publish(
                event.payload,
                exchange=payments_exchange,
                routing_key=settings.payments_new_queue_name,
            )
            await repo.mark_published(event.id)
            outbox_events_published_total.inc()
            log.info('outbox_event_published', event_type=event.event_type)

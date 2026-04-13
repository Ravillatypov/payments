import asyncio
import logging

from payment_service.config import settings
from payment_service.infrastructure.database import get_session
from payment_service.infrastructure.message_queue import (
    broker,
    payments_exchange,
)
from payment_service.infrastructure.repositories.outbox_event import (
    OutboxEventRepository,
)

logger = logging.getLogger(__name__)


async def outbox_publisher_loop(sleep_interval: float = 1.0) -> None:
    """Бесконечный цикл: читает непубликованные Outbox-события и отправляет их в RabbitMQ."""
    logger.info('Outbox publisher started (interval=%.1fs)', sleep_interval)
    while True:
        try:
            await _process_unpublished()
        except Exception:
            logger.exception('Unexpected error in outbox publisher')
        await asyncio.sleep(sleep_interval)


async def _process_unpublished() -> None:
    async with get_session() as session:
        async with session.begin():
            repo = OutboxEventRepository(session)
            events = await repo.get_unpublished(limit=100)
            for event in events:
                await broker.publish(
                    event.payload,
                    exchange=payments_exchange,
                    routing_key=settings.payments_new_queue_name,
                )
                await repo.mark_published(event.id)

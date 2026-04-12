import asyncio

from payment_service.config import settings
from payment_service.infrastructure.database import get_session
from payment_service.infrastructure.message_queue import (
    broker,
    payments_exchange,
)
from payment_service.infrastructure.repositories.outbox_event import (
    OutboxEventRepository,
)


async def outbox_publisher_loop(sleep_interval: float = 1.0) -> None:
    while True:
        async with get_session() as session:
            repo = OutboxEventRepository(session)
            events = await repo.get_unpublished(limit=100)
            for event in events:
                await broker.publish(
                    event.payload,
                    exchange=payments_exchange,
                    routing_key=settings.payments_new_queue_name,
                )
                await repo.mark_published(event.id)
            await session.commit()
        await asyncio.sleep(sleep_interval)

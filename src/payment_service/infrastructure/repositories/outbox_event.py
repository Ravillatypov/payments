import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from payment_service.domain.models import OutboxEvent


@dataclass(frozen=True, slots=True)
class OutboxEventRepository:
    session: AsyncSession

    async def create_event(self, event: OutboxEvent) -> OutboxEvent:
        self.session.add(event)
        await self.session.flush()
        await self.session.refresh(event)
        return event

    async def get_unpublished(self, limit: int = 100) -> list[OutboxEvent]:
        result = await self.session.execute(
            select(OutboxEvent)
            .where(OutboxEvent.published == False)  # noqa: E712
            .order_by(OutboxEvent.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True),
        )
        return list(result.scalars().all())

    async def mark_published(self, event_id: uuid.UUID) -> None:
        await self.session.execute(
            update(OutboxEvent)
            .where(OutboxEvent.id == event_id)
            .values(published=True, published_at=datetime.now(UTC)),
        )

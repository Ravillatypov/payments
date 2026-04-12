import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from payment_service.domain.models import WebhookDelivery


@dataclass
class WebhookDeliveryRepository:
    session: AsyncSession

    async def create(self, delivery: WebhookDelivery) -> WebhookDelivery:
        self.session.add(delivery)
        await self.session.flush()
        return delivery

    async def get_pending(self, max_attempts: int) -> list[WebhookDelivery]:
        """Возвращает записи, которые ещё не доставлены и не исчерпали попытки.

        FOR UPDATE SKIP LOCKED защищает от гонки при нескольких воркерах.
        """
        result = await self.session.execute(
            select(WebhookDelivery)
            .where(
                WebhookDelivery.success == False,  # noqa: E712
                WebhookDelivery.attempt_number < max_attempts,
            )
            .order_by(WebhookDelivery.delivered_at)
            .with_for_update(skip_locked=True),
        )
        return list(result.scalars().all())

    async def record_attempt(
        self,
        delivery_id: uuid.UUID,
        attempt_number: int,
        success: bool,
        response_status: int | None,
        response_body: str | None,
        duration_ms: int,
    ) -> None:
        """Обновляет запись после попытки отправки."""
        await self.session.execute(
            update(WebhookDelivery)
            .where(WebhookDelivery.id == delivery_id)
            .values(
                attempt_number=attempt_number,
                success=success,
                response_status=response_status,
                response_body=response_body,
                duration_ms=duration_ms,
                delivered_at=datetime.now(UTC),
            ),
        )

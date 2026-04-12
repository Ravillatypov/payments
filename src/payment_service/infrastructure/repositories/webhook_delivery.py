import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select, update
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
        """Возвращает записи готовые к отправке с учётом экспоненциального backoff.

        next_retry_at = delivered_at + 2^attempt_number секунд:
          attempt 0 → +1 сек  (фактически сразу)
          attempt 1 → +10 сек
          attempt 2 → +100 сек
          attempt 3 → +1000 сек

        FOR UPDATE SKIP LOCKED защищает от гонки при нескольких воркерах.
        """
        next_retry_at = WebhookDelivery.delivered_at + func.make_interval(
            0,
            0,
            0,
            0,
            0,
            0,  # years, months, weeks, days, hours, mins
            func.power(10, WebhookDelivery.attempt_number),  # secs
        )
        result = await self.session.execute(
            select(WebhookDelivery)
            .where(
                WebhookDelivery.success == False,  # noqa: E712
                WebhookDelivery.attempt_number < max_attempts,
                next_retry_at <= func.now(),
            )
            .order_by(next_retry_at)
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

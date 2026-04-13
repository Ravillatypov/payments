import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from payment_service.domain.enums import PaymentStatus
from payment_service.domain.models import Payment


@dataclass(frozen=True, slots=True)
class PaymentRepository:
    session: AsyncSession

    async def create(self, payment: Payment) -> Payment:
        self.session.add(payment)
        await self.session.flush()
        await self.session.refresh(payment)
        return payment

    async def get_by_id(self, payment_id: uuid.UUID) -> Payment | None:
        result = await self.session.execute(
            select(Payment).where(Payment.id == payment_id),
        )
        return result.scalar_one_or_none()

    async def get_by_idempotency_key(self, key: str) -> Payment | None:
        result = await self.session.execute(
            select(Payment).where(Payment.idempotency_key == key),
        )
        return result.scalar_one_or_none()

    async def update_status(
        self,
        payment_id: uuid.UUID,
        status: PaymentStatus,
        processed_at: datetime | None = None,
    ) -> None:
        values: dict = {'status': status, 'updated_at': datetime.now(UTC)}
        if processed_at is not None:
            values['processed_at'] = processed_at

        await self.session.execute(
            update(Payment).where(Payment.id == payment_id).values(**values),
        )

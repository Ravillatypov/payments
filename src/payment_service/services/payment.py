import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy.exc import IntegrityError

from payment_service.domain.enums import CurrencyCode, EventType, PaymentStatus
from payment_service.domain.models import OutboxEvent, Payment
from payment_service.infrastructure.repositories.outbox_event import (
    OutboxEventRepository,
)
from payment_service.infrastructure.repositories.payment import (
    PaymentRepository,
)


@dataclass(frozen=True, slots=True)
class PaymentService:
    payments: PaymentRepository
    outbox: OutboxEventRepository

    async def create_payment(
        self,
        idempotency_key: str,
        amount: Decimal,
        currency: CurrencyCode,
        description: str,
        webhook_url: str,
        meta_data: dict | None = None,
    ) -> Payment:
        existing = await self.payments.get_by_idempotency_key(idempotency_key)
        if existing is not None:
            return existing

        payment = Payment(
            idempotency_key=idempotency_key,
            amount=amount,
            currency=currency,
            description=description,
            webhook_url=webhook_url,
            meta_data=meta_data,
            status=PaymentStatus.PENDING,
        )

        try:
            async with self.payments.session.begin_nested():
                await self.payments.create(payment)
                event = OutboxEvent(
                    aggregate_id=payment.id,
                    event_type=EventType.PAYMENT_CREATED,
                    payload={
                        'payment_id': str(payment.id),
                        'amount': str(payment.amount),
                        'currency': payment.currency,
                        'webhook_url': payment.webhook_url,
                    },
                )
                await self.outbox.create_event(event)
        except IntegrityError:
            # Concurrent request with same idempotency_key already inserted — return that record.
            existing = await self.payments.get_by_idempotency_key(idempotency_key)
            if existing is not None:
                return existing
            raise

        return payment

    async def get_payment(self, payment_id: uuid.UUID) -> Payment | None:
        return await self.payments.get_by_id(payment_id)

import uuid
from datetime import datetime
from decimal import Decimal

from pydantic import AnyHttpUrl, BaseModel, Field

from payment_service.domain.enums import CurrencyCode, PaymentStatus


class CreatePaymentRequest(BaseModel):
    amount: Decimal = Field(gt=0, decimal_places=2)
    currency: CurrencyCode
    description: str = Field(default='', max_length=500)
    metadata: dict | None = None
    webhook_url: AnyHttpUrl


class CreatePaymentResponse(BaseModel):
    payment_id: uuid.UUID
    status: PaymentStatus
    created_at: datetime


class PaymentResponse(BaseModel):
    id: uuid.UUID
    status: PaymentStatus
    amount: Decimal
    currency: CurrencyCode
    description: str
    webhook_url: str
    created_at: datetime
    processed_at: datetime | None

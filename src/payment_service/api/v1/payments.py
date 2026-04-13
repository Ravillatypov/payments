import uuid

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from starlette import status

from payment_service.api.deps import verify_api_key
from payment_service.api.v1.schemas import (
    CreatePaymentRequest,
    CreatePaymentResponse,
    PaymentResponse,
)
from payment_service.infrastructure.database import get_session
from payment_service.infrastructure.repositories.outbox_event import (
    OutboxEventRepository,
)
from payment_service.infrastructure.repositories.payment import (
    PaymentRepository,
)
from payment_service.services.payment import PaymentService

router = APIRouter(prefix='/api/v1/payments', tags=['payments'], dependencies=[Depends(verify_api_key)])


def _build_service(session: AsyncSession) -> PaymentService:
    return PaymentService(
        payments=PaymentRepository(session),
        outbox=OutboxEventRepository(session),
    )


@router.post('/', status_code=status.HTTP_202_ACCEPTED, response_model=CreatePaymentResponse)
async def create_payment(
    body: CreatePaymentRequest,
    idempotency_key: str = Header(..., alias='Idempotency-Key'),
    session: AsyncSession = Depends(get_session),
) -> CreatePaymentResponse:
    payment = await _build_service(session).create_payment(
        idempotency_key=idempotency_key,
        amount=body.amount,
        currency=body.currency.value,
        description=body.description,
        meta_data=body.metadata,
        webhook_url=str(body.webhook_url),
    )
    return CreatePaymentResponse(
        payment_id=payment.id,
        status=payment.status,
        created_at=payment.created_at,
    )


@router.get('/{payment_id}', response_model=PaymentResponse)
async def get_payment(
    payment_id: uuid.UUID,
    session: AsyncSession = Depends(get_session),
) -> PaymentResponse:
    payment = await _build_service(session).get_payment(payment_id)
    if payment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail='Payment not found')
    return PaymentResponse(
        id=payment.id,
        status=payment.status,
        amount=payment.amount,
        currency=payment.currency,
        description=payment.description,
        webhook_url=str(payment.webhook_url),
        created_at=payment.created_at,
        processed_at=payment.processed_at,
    )

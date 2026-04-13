import uuid
from decimal import Decimal

import pytest

from tests.factories import PaymentFactory


def _payment_payload(faker, **overrides):
    return {
        'amount': '100.00',
        'currency': 'usd',
        'description': faker.sentence(),
        'webhook_url': f'https://example.com/wh/{uuid.uuid4()}',
        **overrides,
    }


def _headers(api_key, idempotency_key=None):
    return {
        'X-API-Key': api_key,
        'Idempotency-Key': idempotency_key or str(uuid.uuid4()),
    }


# ── POST /api/v1/payments/ ────────────────────────────────────────────────────


async def test_create_payment_returns_202(client, api_key, faker):
    # Act
    resp = await client.post('/api/v1/payments/', json=_payment_payload(faker), headers=_headers(api_key))

    # Assert
    assert resp.status_code == 202


async def test_create_payment_response_has_required_fields(client, api_key, faker):
    # Act
    resp = await client.post('/api/v1/payments/', json=_payment_payload(faker), headers=_headers(api_key))

    # Assert
    body = resp.json()
    assert 'payment_id' in body
    assert 'status' in body
    assert 'created_at' in body


async def test_create_payment_status_is_pending(client, api_key, faker):
    # Act
    resp = await client.post('/api/v1/payments/', json=_payment_payload(faker), headers=_headers(api_key))

    # Assert
    assert resp.json()['status'] == 'pending'


async def test_create_payment_without_api_key_returns_401(client, faker):
    # Act
    resp = await client.post(
        '/api/v1/payments/',
        json=_payment_payload(faker),
        headers={'Idempotency-Key': str(uuid.uuid4())},
    )

    # Assert
    assert resp.status_code == 401


async def test_create_payment_without_idempotency_key_returns_422(client, api_key, faker):
    # Act
    resp = await client.post(
        '/api/v1/payments/',
        json=_payment_payload(faker),
        headers={'X-API-Key': api_key},
    )

    # Assert
    assert resp.status_code == 422


@pytest.mark.parametrize('amount', ['0', '-1', '1.234', 'abc'])
async def test_create_payment_invalid_amount_returns_422(client, api_key, faker, amount):
    # Act
    resp = await client.post(
        '/api/v1/payments/',
        json=_payment_payload(faker, amount=amount),
        headers=_headers(api_key),
    )

    # Assert
    assert resp.status_code == 422


async def test_create_payment_idempotent_returns_same_payment_id(client, api_key, faker):
    # Arrange
    headers = _headers(api_key)
    payload = _payment_payload(faker)

    # Act
    resp1 = await client.post('/api/v1/payments/', json=payload, headers=headers)
    resp2 = await client.post('/api/v1/payments/', json=payload, headers=headers)

    # Assert
    assert resp1.status_code == 202
    assert resp2.status_code == 202
    assert resp1.json()['payment_id'] == resp2.json()['payment_id']


# ── GET /api/v1/payments/{payment_id} ────────────────────────────────────────


async def test_get_payment_returns_200(client, api_key, faker):
    # Arrange
    create_resp = await client.post(
        '/api/v1/payments/',
        json=_payment_payload(faker),
        headers=_headers(api_key),
    )
    payment_id = create_resp.json()['payment_id']

    # Act
    resp = await client.get(f'/api/v1/payments/{payment_id}', headers={'X-API-Key': api_key})

    # Assert
    assert resp.status_code == 200


async def test_get_payment_returns_correct_fields(client, api_key, faker):
    # Arrange
    payload = _payment_payload(faker)
    create_resp = await client.post('/api/v1/payments/', json=payload, headers=_headers(api_key))
    payment_id = create_resp.json()['payment_id']

    # Act
    resp = await client.get(f'/api/v1/payments/{payment_id}', headers={'X-API-Key': api_key})

    # Assert
    body = resp.json()
    assert body['id'] == payment_id
    assert body['status'] == 'pending'
    assert body['currency'] == payload['currency']
    assert Decimal(body['amount']) == Decimal(payload['amount'])


async def test_get_payment_not_found_returns_404(client, api_key):
    # Act
    resp = await client.get(f'/api/v1/payments/{uuid.uuid4()}', headers={'X-API-Key': api_key})

    # Assert
    assert resp.status_code == 404


async def test_get_payment_invalid_uuid_returns_422(client, api_key):
    # Act
    resp = await client.get('/api/v1/payments/not-a-uuid', headers={'X-API-Key': api_key})

    # Assert
    assert resp.status_code == 422


async def test_get_payment_without_api_key_returns_401(client, faker):
    # Act
    resp = await client.get(f'/api/v1/payments/{uuid.uuid4()}')

    # Assert
    assert resp.status_code == 401

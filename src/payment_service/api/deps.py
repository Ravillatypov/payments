import secrets

from fastapi import HTTPException, Security
from fastapi.security import APIKeyHeader
from starlette import status

from payment_service.config import settings

api_key_header = APIKeyHeader(name='X-API-Key')


def verify_api_key(api_key: str = Security(api_key_header)) -> None:
    if not secrets.compare_digest(api_key, settings.api_key):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail='Invalid API key')

import subprocess
from collections.abc import AsyncGenerator

import pytest
from faker import Faker
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from payment_service.config import settings
from payment_service.infrastructure.database import get_session
from payment_service.main import app


@pytest.fixture(scope='session')
def faker() -> Faker:
    return Faker()


@pytest.fixture(scope='session')
def anyio_backend() -> str:
    return 'asyncio'


@pytest.fixture(scope='session')
async def engine():
    subprocess.run(['alembic', 'upgrade', 'head'], check=True)
    async_engine = create_async_engine(settings.database_url)
    yield async_engine
    await async_engine.dispose()


@pytest.fixture
async def session(engine) -> AsyncGenerator[AsyncSession, None]:
    async with engine.connect() as conn:
        await conn.begin()
        async_session = AsyncSession(bind=conn, join_transaction_mode='create_savepoint')
        yield async_session
        await conn.rollback()


@pytest.fixture
def api_key() -> str:
    return settings.api_key


@pytest.fixture
async def client(session: AsyncSession, api_key: str) -> AsyncGenerator[AsyncClient, None]:
    async def _override_get_session() -> AsyncGenerator[AsyncSession, None]:
        yield session

    app.dependency_overrides[get_session] = _override_get_session
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as c:
        yield c
    app.dependency_overrides.clear()

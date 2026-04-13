import subprocess
import sys
from collections.abc import AsyncGenerator

import pytest
from faker import Faker
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from payment_service.config import settings
from payment_service.domain.models import Base
from payment_service.infrastructure.database import get_session
from payment_service.main import app


@pytest.fixture(scope='session')
def faker() -> Faker:
    return Faker()


@pytest.fixture(scope='session')
def run_migrations():
    """Запускает alembic upgrade head один раз за сессию (синхронно)."""
    subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', 'head'], check=True)


@pytest.fixture
async def engine(run_migrations):
    # NullPool: каждая сессия получает собственное соединение без переиспользования,
    # что исключает ошибку asyncpg "another operation is in progress"
    async_engine = create_async_engine(settings.database_url, poolclass=NullPool)
    yield async_engine
    await async_engine.dispose()


@pytest.fixture
async def session(engine) -> AsyncGenerator[AsyncSession, None]:
    async with AsyncSession(engine, expire_on_commit=False) as s:
        yield s


@pytest.fixture(autouse=True)
async def clean_tables(engine) -> AsyncGenerator[None, None]:
    """Очищает все таблицы после каждого теста вместо rollback-изоляции.

    Удаляем в обратном порядке зависимостей (sorted_tables даёт топологический порядок).
    Поскольку явных FK в моделях нет — порядок здесь не критичен, но это хорошая практика.
    """
    yield
    async with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            await conn.execute(table.delete())


@pytest.fixture
def api_key() -> str:
    return settings.api_key


@pytest.fixture
async def client(session: AsyncSession) -> AsyncGenerator[AsyncClient, None]:
    async def _override_get_session() -> AsyncGenerator[AsyncSession, None]:
        yield session

    app.dependency_overrides[get_session] = _override_get_session
    async with AsyncClient(transport=ASGITransport(app=app), base_url='http://test') as c:
        yield c
    app.dependency_overrides.clear()

import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from payment_service.infrastructure.repositories.outbox_event import (
    OutboxEventRepository,
)
from tests.factories import OutboxEventFactory


@pytest.fixture
def repo(session):
    return OutboxEventRepository(session)


async def test_create_event_saves_event(repo):
    # Arrange
    event = OutboxEventFactory()

    # Act
    result = await repo.create_event(event)

    # Assert
    assert result.id == event.id
    assert result.published is False


async def test_get_unpublished_returns_only_unpublished(repo, session):
    # Arrange
    published = [OutboxEventFactory(published=True) for _ in range(2)]
    unpublished = [OutboxEventFactory(published=False) for _ in range(2)]
    for e in published + unpublished:
        session.add(e)
    await session.flush()

    # Act
    result = await repo.get_unpublished()

    # Assert
    result_ids = {e.id for e in result}
    assert result_ids == {e.id for e in unpublished}


async def test_get_unpublished_respects_limit(repo, session):
    # Arrange
    events = [OutboxEventFactory(published=False) for _ in range(5)]
    for e in events:
        session.add(e)
    await session.flush()

    # Act
    result = await repo.get_unpublished(limit=3)

    # Assert
    assert len(result) == 3


async def test_get_unpublished_orders_by_created_at(repo, session):
    # Arrange — создаём с явными временными метками через raw SQL чтобы контролировать порядок
    older = OutboxEventFactory(published=False)
    newer = OutboxEventFactory(published=False)
    session.add(older)
    await session.flush()
    # небольшая пауза чтобы server_default дал разные значения
    await asyncio.sleep(0.01)
    session.add(newer)
    await session.flush()

    # Act
    result = await repo.get_unpublished()

    # Assert — older должен быть первым
    ids = [e.id for e in result]
    assert ids.index(older.id) < ids.index(newer.id)


async def test_mark_published_sets_flag(repo, session):
    # Arrange
    event = OutboxEventFactory(published=False)
    session.add(event)
    await session.flush()

    # Act
    await repo.mark_published(event.id)
    await session.flush()
    result = await repo.get_unpublished()

    # Assert
    assert all(e.id != event.id for e in result)


async def test_mark_published_sets_published_at(repo, session):
    # Arrange
    event = OutboxEventFactory(published=False)
    session.add(event)
    await session.flush()

    # Act
    await repo.mark_published(event.id)
    await session.flush()

    # Assert — перечитываем запись
    from sqlalchemy import select

    from payment_service.domain.models import OutboxEvent

    row = (await session.execute(select(OutboxEvent).where(OutboxEvent.id == event.id))).scalar_one()
    assert row.published_at is not None

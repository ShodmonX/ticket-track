import os
from uuid import uuid4

import pytest_asyncio
from sqlalchemy import text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# Never load a developer's Telegram credentials or application database in tests.
os.environ.update(
    BOT_TOKEN="123456789:ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghi",
    ADMIN_ID="123456789",
    ADMIN_USERNAME="example_admin",
    POSTGRES_USER="ticket_track_test",
    POSTGRES_PASSWORD="test-only-password",
    POSTGRES_DB="ticket_track_test",
    POSTGRES_HOST="127.0.0.1",
    POSTGRES_PORT="55432",
    SQL_ECHO="false",
)

from shared.models import Base  # noqa: E402


@pytest_asyncio.fixture
async def sessions(monkeypatch):
    from shared import database

    url = os.environ.get(
        "TEST_DATABASE_URL",
        "postgresql+asyncpg://ticket_track_test:test-only-password@127.0.0.1:55432/ticket_track_test",
    )
    schema = "test_" + uuid4().hex
    admin_engine = create_async_engine(url)
    async with admin_engine.begin() as connection:
        await connection.execute(text(f'CREATE SCHEMA "{schema}"'))
    engine = create_async_engine(
        url, connect_args={"server_settings": {"search_path": schema}}
    )
    try:
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
        factory = async_sessionmaker(engine, expire_on_commit=False)
        monkeypatch.setattr(database, "async_session", factory)
        yield factory
        assert engine.pool.checkedout() == 0
    finally:
        await engine.dispose()
        async with admin_engine.begin() as connection:
            await connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
        await admin_engine.dispose()

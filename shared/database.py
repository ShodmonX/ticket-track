from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from sqlalchemy.orm import DeclarativeBase

from bot.core.config import settings


engine = create_async_engine(
    settings.DATABASE_ASYNC_URL,
    echo=settings.SQL_ECHO,
)

async_session = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


@asynccontextmanager
async def get_db_session() -> AsyncIterator[AsyncSession]:
    """Yield a session; callers commit explicitly, and exit rolls back pending work."""
    async with async_session() as session:
        yield session

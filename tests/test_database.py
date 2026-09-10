import pytest
from sqlalchemy import func, select

from shared.database import get_db_session
from shared.models import User


async def test_session_commit_and_rollback_on_failure(sessions):
    async with get_db_session() as session:
        session.add(User(telegram_id=1, chat_id=1, first_name="Test"))
        await session.commit()
    with pytest.raises(RuntimeError, match="abort"):
        async with get_db_session() as session:
            session.add(User(telegram_id=2, chat_id=2, first_name="Rollback"))
            await session.flush()
            raise RuntimeError("abort")
    async with sessions() as session:
        assert await session.scalar(select(func.count(User.telegram_id))) == 1

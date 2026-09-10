import pytest
from pydantic import ValidationError
from sqlalchemy.engine import make_url

from bot.core.config import Settings


@pytest.mark.parametrize("field", ["BOT_TOKEN", "POSTGRES_PASSWORD"])
def test_required_secrets_reject_missing_and_empty(monkeypatch, field):
    monkeypatch.delenv(field)
    with pytest.raises(ValidationError):
        Settings(_env_file=None)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, **{field: ""})


def test_database_urls_preserve_special_characters():
    settings = Settings(_env_file=None, POSTGRES_PASSWORD="fake@pass:/%?#")
    for value in (settings.DATABASE_SYNC_URL, settings.DATABASE_ASYNC_URL):
        assert make_url(value).password == "fake@pass:/%?#"
    assert settings.SQL_ECHO is False

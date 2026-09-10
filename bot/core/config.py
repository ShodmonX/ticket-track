from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL


class Settings(BaseSettings):
    BOT_TOKEN: str = Field(min_length=1, repr=False)
    ADMIN_ID: int = Field(gt=0)
    ADMIN_USERNAME: str = Field(min_length=1)

    POSTGRES_USER: str = "ticket_track"
    POSTGRES_PASSWORD: str = Field(min_length=1, repr=False)
    POSTGRES_DB: str = "ticket_track"
    POSTGRES_HOST: str = "localhost"
    POSTGRES_PORT: int = Field(default=5432, ge=1, le=65535)
    SQL_ECHO: bool = False

    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = Field(default=6379, ge=1, le=65535)

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", hide_input_in_errors=True
    )

    def _database_url(self, driver: str) -> str:
        return URL.create(
            driver,
            username=self.POSTGRES_USER,
            password=self.POSTGRES_PASSWORD,
            host=self.POSTGRES_HOST,
            port=self.POSTGRES_PORT,
            database=self.POSTGRES_DB,
        ).render_as_string(hide_password=False)

    @property
    def DATABASE_SYNC_URL(self) -> str:
        return self._database_url("postgresql+psycopg2")

    @property
    def DATABASE_ASYNC_URL(self) -> str:
        return self._database_url("postgresql+asyncpg")

    @property
    def REDIS_URL(self) -> str:
        return f"redis://{self.REDIS_HOST}:{self.REDIS_PORT}/0"


settings = Settings()

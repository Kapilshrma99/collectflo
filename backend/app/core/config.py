from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=("../.env", ".env"), extra="ignore")

    environment: Literal["development", "test", "production"] = "development"
    database_url: str = ""
    postgres_user: str = "collectflow"
    postgres_password: str = ""
    postgres_db: str = "collectflow"
    db_port: int = 5440
    redis_port: int = 6390
    redis_url: str = ""
    secret_key: str = Field(min_length=32)
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    app_base_url: str = "http://localhost:8088"
    cookie_secure: bool = False
    storage_dir: str = "storage"
    max_upload_bytes: int = 10 * 1024 * 1024
    import_max_rows: int = 5000

    email_backend: Literal["console", "smtp"] = "console"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""

    ai_provider: Literal["disabled", "gemini"] = "disabled"
    gemini_api_key: str = ""
    gemini_model: str = ""

    @model_validator(mode="after")
    def fill_urls(self):
        # Outside Docker the URLs are derived from the ports in .env.
        if not self.database_url:
            self.database_url = (
                f"postgresql+psycopg://{self.postgres_user}:{self.postgres_password}"
                f"@127.0.0.1:{self.db_port}/{self.postgres_db}"
            )
        if not self.redis_url:
            self.redis_url = f"redis://127.0.0.1:{self.redis_port}/0"
        if self.environment == "production" and not self.cookie_secure:
            raise ValueError("COOKIE_SECURE must be true in production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration, read only from environment variables."""

    model_config = SettingsConfigDict(extra="ignore")

    app_env: Literal["development", "test", "production"] = "development"
    app_base_url: str = "http://localhost:3000"
    timezone: str = "Asia/Bishkek"
    database_url: SecretStr
    redis_url: SecretStr

    # The minimum also rejects the placeholder from .env.example.
    jwt_secret: Annotated[SecretStr, Field(min_length=32)]
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    email_verification_ttl_hours: int = 24
    password_reset_ttl_minutes: int = 30

    smtp_host: str = "localhost"
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from: str = "noreply@example.org"
    smtp_use_tls: bool = True

    @property
    def secure_cookies(self) -> bool:
        return self.app_base_url.startswith("https://")


@lru_cache
def get_settings() -> Settings:
    return Settings()

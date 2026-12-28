from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Runtime configuration, read only from environment variables."""

    model_config = SettingsConfigDict(
        extra="ignore",
        hide_input_in_errors=True,  # the input holds passwords, and errors go to the log
    )

    app_env: Literal["development", "test", "production"] = "development"
    app_base_url: str = "http://localhost:3000"
    # Development only: a second address of the same site, to try it from a phone.
    lan_origin: str = ""
    timezone: str = "Asia/Bishkek"
    database_url: SecretStr
    redis_url: SecretStr

    # The minimum also rejects the placeholder from .env.example.
    jwt_secret: Annotated[SecretStr, Field(min_length=32)]
    access_token_minutes: int = 15
    refresh_token_days: int = 14
    email_verification_ttl_hours: int = 24
    password_reset_ttl_minutes: int = 30
    invitation_ttl_days: int = 7
    # Longer than a reset people ask for themselves: they may not be at their mail.
    admin_reset_ttl_hours: int = 24

    smtp_host: str = "localhost"
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_from: str = "noreply@example.org"
    smtp_use_tls: bool = True  # STARTTLS; port 465 is encrypted from the start either way

    # Where the backup service writes, to notice when it stops.
    backup_dir: str = ""
    # Told about problems. A person at Gorono or whoever runs the server.
    alert_email: str = ""
    # Requested while everything is well, so an outside service can notice when it is not.
    heartbeat_url: str = ""

    @model_validator(mode="after")
    def production_is_safe(self) -> "Settings":
        """Refuse to start rather than run a public server with development settings."""
        if self.app_env != "production":
            return self
        if not self.app_base_url.startswith("https://") or self.app_base_url.endswith("/"):
            raise ValueError("APP_BASE_URL must start with https:// and have no final slash")
        if self.lan_origin:
            raise ValueError("LAN_ORIGIN is for development only")
        if not (self.smtp_use_tls or self.smtp_port == 465):
            raise ValueError("SMTP must be encrypted: set SMTP_USE_TLS=true or SMTP_PORT=465")
        if self.smtp_from.endswith("@example.org"):
            raise ValueError("SMTP_FROM must be a real address")
        if self.heartbeat_url and not self.heartbeat_url.startswith("https://"):
            raise ValueError("HEARTBEAT_URL must start with https://")
        return self

    @property
    def secure_cookies(self) -> bool:
        return self.app_base_url.startswith("https://")


@lru_cache
def get_settings() -> Settings:
    return Settings()

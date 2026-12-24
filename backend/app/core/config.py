"""Application settings for DA.HEMA Intelligence.

Configuration comes from the environment (prefix ``DAHEMA_``) or a local
``.env`` file. Every option here is free and open source; nothing requires a
paid plan or a paid API.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

Environment = Literal["local", "test", "staging", "production"]
LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class Settings(BaseSettings):
    """Runtime configuration for the API."""

    model_config = SettingsConfigDict(
        env_prefix="DAHEMA_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "DA.HEMA Intelligence"
    product_category: str = "Decision Intelligence Operating System"
    tagline: str = "Turn Business Data Into Smarter Decisions."
    version: str = "0.1.0"
    environment: Environment = "local"
    debug: bool = False
    log_level: LogLevel = "INFO"
    api_v1_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./dahema_dev.db"
    cors_origins: list[str] = []

    # Outgoing mail. Empty by default: with nothing set, the application says
    # sending is not configured instead of pretending to send.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_starttls: bool = True

    @field_validator("api_v1_prefix")
    @classmethod
    def _normalise_prefix(cls, value: str) -> str:
        if not value.startswith("/"):
            raise ValueError("api_v1_prefix must start with '/'")
        return value.rstrip("/") or "/"

    @field_validator("database_url")
    @classmethod
    def _supported_database(cls, value: str) -> str:
        allowed = ("sqlite://", "postgresql://", "postgresql+psycopg://")
        if not value.startswith(allowed):
            raise ValueError(
                "database_url must be a sqlite:// or postgresql:// URL, got: " + value
            )
        return value


def smtp_configured(settings: "Settings") -> bool:
    """True only when a host and a from address are both set."""

    return bool(settings.smtp_host.strip() and settings.smtp_from.strip())


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings object (cached)."""
    return Settings()

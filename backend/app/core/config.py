"""Application settings for DA.HEMA Intelligence.

Configuration comes from the environment (prefix ``DAHEMA_``) or a local
``.env`` file. Every option here is free and open source; nothing requires a
paid plan or a paid API.
"""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import field_validator, model_validator
from pydantic import AliasChoices, Field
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
    # Scheduled synchronisation: a background thread that runs due schedules.
    sync_worker_enabled: bool = True
    sync_worker_interval_seconds: int = 60
    debug: bool = False
    log_level: LogLevel = "INFO"
    api_v1_prefix: str = "/api/v1"
    # DAHEMA_DATABASE_URL is ours; the other three are what hosting platforms
    # and database providers export by default. A Neon or Railway connection
    # string is picked up without renaming it (review: storage durability).
    database_url: str = Field(
        default="sqlite:///./dahema_dev.db",
        validation_alias=AliasChoices(
            "DAHEMA_DATABASE_URL", "DATABASE_URL", "POSTGRES_URL", "POSTGRESQL_URL"
        ),
    )
    port: int = 8000
    # Where a host mounts its volume. Everything durable lives under it.
    volume_dir: str = "/data"
    secret_key: str = ""
    uploads_dir: str = "./uploads"
    # The largest file the import accepts. A row is what the database stores,
    # so this is not the only ceiling: profiling refuses a file with more than
    # 200,000 rows and keeps the first 50,000 of them. 25 MB is the size at
    # which a normal business table reaches that row count.
    max_upload_mb: int = 25
    cors_origins: list[str] = []

    # Cookies: set DAHEMA_COOKIE_SECURE=true on any HTTPS deployment so the
    # session cookie is never sent over plain HTTP. A production or staging
    # environment, or an https public address, turns it on at start-up even when
    # the flag is left at its default (see app/core/runtime.py).
    cookie_secure: bool = False
    # "lax" lets a link from another site open the app still signed in; "strict"
    # does not. Both refuse the cookie on a cross-site POST, and every write
    # also needs the CSRF token, so "lax" is the default.
    cookie_samesite: Literal["lax", "strict"] = "lax"

    # Sessions are server-side rows. The absolute lifetime is a hard stop, the
    # idle timeout closes a session nobody is using, and the rotation interval
    # replaces the token of a session that is being used, so a copied cookie has
    # a short useful life.
    session_ttl_hours: int = 12
    session_idle_minutes: int = 120
    session_rotate_minutes: int = 60

    # The public address, when the app is served behind a proxy, so anything
    # that needs an absolute link can build one.
    public_base_url: str = ""

    # Outgoing mail. Empty by default: with nothing set, the application says
    # sending is not configured instead of pretending to send.
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_starttls: bool = True

    # Some hosts block outbound SMTP. With email_provider="resend" or
    # email_provider="brevo" the same message goes out over HTTPS instead, and
    # SMTP stays available locally. Both HTTPS transports are kept side by side:
    # whichever one has a key is the one an operator can switch to.
    email_provider: Literal["smtp", "resend", "brevo"] = "smtp"
    resend_api_key: str = ""
    resend_from: str = ""
    brevo_api_key: str = ""
    brevo_from: str = ""

    # The break-glass way back into the workspace that already exists: a long
    # random string held only in this environment. Empty closes the route.
    claim_token: str = ""

    @model_validator(mode="after")
    def _defaults_for_a_hosted_run(self) -> "Settings":
        """On a host with a mounted volume, keep data there unless told otherwise.

        The volume is the only place that survives a redeploy, so a database that
        defaults to the working directory would be wiped on every deploy.
        """

        volume = Path(self.volume_dir)
        if volume.is_dir():
            if not any(os.environ.get(n) for n in ("DAHEMA_DATABASE_URL", "DATABASE_URL", "POSTGRES_URL", "POSTGRESQL_URL")) and self.database_url.endswith("dahema_dev.db"):
                object.__setattr__(
                    self, "database_url", "sqlite:///" + str((volume / "app.db").resolve())
                )
            if "DAHEMA_UPLOADS_DIR" not in os.environ and self.uploads_dir == "./uploads":
                object.__setattr__(self, "uploads_dir", str(volume / "uploads"))
        return self

    @field_validator("api_v1_prefix")
    @classmethod
    def _normalise_prefix(cls, value: str) -> str:
        if not value.startswith("/"):
            raise ValueError("api_v1_prefix must start with '/'")
        return value.rstrip("/") or "/"

    @field_validator("database_url")
    @classmethod
    def _supported_database(cls, value: str) -> str:
        """Accept the spellings a hosting platform actually hands out.

        ``postgres://`` is what several platforms export and SQLAlchemy does not
        know it; ``postgresql+psycopg2://`` and ``postgresql+psycopg://`` are
        both valid driver-qualified URLs. Anything else is refused rather than
        left to fail later at connection time.
        """
        if value.startswith("sqlite://"):
            return value
        if value.startswith("postgres://"):
            return "postgresql://" + value[len("postgres://") :]
        if value.startswith("postgresql://") or value.startswith("postgresql+"):
            return value
        raise ValueError(
            "database_url must be a sqlite:// or postgresql:// URL, got: " + value
        )


def smtp_configured(settings: "Settings") -> bool:
    """True only when a host and a from address are both set."""

    return bool(settings.smtp_host.strip() and settings.smtp_from.strip())


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings object (cached)."""
    return Settings()

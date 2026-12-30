"""Zero-configuration defaults for a hosted run.

The owner of the installation should be able to attach a volume at /data and
press deploy, with no variables to fill in. This module fills the gaps once, at
start-up, and says in the log exactly which default it took, so a surprise is
visible instead of silent.
"""

from __future__ import annotations

import os
import secrets
from pathlib import Path

from app.core.config import Settings, get_settings

def _data_dir(settings: Settings) -> Path:
    volume = Path(settings.volume_dir)
    return volume if volume.is_dir() else Path(".")


def _log(message: str) -> None:
    # Printed as well as logged: a host's build log is where a person looks first.
    print("[startup] " + message, flush=True)


HOST_MARKERS = ("RAILWAY_ENVIRONMENT", "RAILWAY_PUBLIC_DOMAIN", "RAILWAY_SERVICE_ID", "RAILWAY_PROJECT_ID")


def _host_marker() -> str:
    for name in HOST_MARKERS:
        value = os.environ.get(name, "").strip()
        if value:
            return name + "=" + value
    return ""


def prepare(settings: Settings) -> Settings:
    data_dir = _data_dir(settings)
    notes: list[str] = []

    # A hosted run should not need anyone to set an environment variable: the
    # host says who it is, and this is the only place that decides.
    marker = _host_marker()
    if marker and "DAHEMA_ENVIRONMENT" not in os.environ and settings.environment == "local":
        settings.environment = "production"
        notes.append("environment: production, detected from " + marker)

    if "DAHEMA_DATABASE_URL" not in os.environ and settings.database_url.endswith("dahema_dev.db"):
        target = data_dir / "app.db"
        settings.database_url = "sqlite:///" + str(target.resolve())
        notes.append("database: no DAHEMA_DATABASE_URL, using " + str(target.resolve()))

    if "DAHEMA_UPLOADS_DIR" not in os.environ and settings.uploads_dir == "./uploads":
        settings.uploads_dir = str(data_dir / "uploads")
        notes.append("uploads: no DAHEMA_UPLOADS_DIR, using " + settings.uploads_dir)
    try:
        Path(settings.uploads_dir).mkdir(parents=True, exist_ok=True)
    except OSError as error:  # a read-only host is a real possibility
        notes.append("uploads: could not create " + settings.uploads_dir + " (" + str(error) + ")")

    if not settings.secret_key.strip():
        key_file = data_dir / ".secret_key"
        if key_file.is_file():
            settings.secret_key = key_file.read_text(encoding="utf-8").strip()
            notes.append("secret key: read from " + str(key_file))
        else:
            generated = secrets.token_urlsafe(48)
            try:
                key_file.write_text(generated, encoding="utf-8")
                os.chmod(key_file, 0o600)
                notes.append("secret key: generated once and saved to " + str(key_file))
            except OSError:
                notes.append("secret key: generated in memory only (the volume is not writable)")
            settings.secret_key = generated

    if not settings.public_base_url.strip():
        domain = os.environ.get("RAILWAY_PUBLIC_DOMAIN", "").strip()
        if domain:
            if not domain.startswith("http"):
                domain = "https://" + domain
            settings.public_base_url = domain.rstrip("/")
            notes.append("public address: " + settings.public_base_url + " (from RAILWAY_PUBLIC_DOMAIN)")
        elif marker:
            notes.append(
                "public address: no RAILWAY_PUBLIC_DOMAIN yet, so links stay relative; "
                "generate a domain in the host's Networking tab and redeploy"
            )

    https_public = settings.public_base_url.lower().startswith("https://")
    if (settings.environment in ("production", "staging") or https_public) and not settings.cookie_secure:
        # A production host, or any host with an https public address, is
        # reached over HTTPS; keeping the session cookie off plain HTTP is the
        # safe default there rather than something to remember to switch on.
        settings.cookie_secure = True
        notes.append(
            "cookies: secure=true because the environment is "
            + settings.environment
            + (" and the public address is https" if https_public else "")
        )

    for note in notes:
        _log(note)
    _log(
        "effective: environment=%s database=%s uploads=%s cookie_secure=%s public_base_url=%s"
        % (
            settings.environment,
            settings.database_url.split("@")[-1],
            settings.uploads_dir,
            settings.cookie_secure,
            settings.public_base_url or "(relative links)",
        )
    )
    return settings


REQUIRED_TABLES = ("permissions", "roles", "users", "memberships", "datasets", "decisions")


def assert_schema_present(engine, settings: Settings | None = None) -> None:
    """Refuse to serve a database that has no schema.

    A half-migrated deployment is worse than a stopped one: it answers every
    request with an internal error and says nothing useful. This makes the
    failure name itself at start-up instead.
    """

    from sqlalchemy import inspect

    settings = settings or get_settings()
    if settings.environment not in ("production", "staging"):
        # A developer's scratch database is built by the tests; only a deployed
        # installation is refused, which is where a silent half-migration bites.
        return
    if str(engine.url).endswith(":memory:"):
        return
    tables = set(inspect(engine).get_table_names())
    missing = sorted(set(REQUIRED_TABLES) - tables)
    if not missing:
        return
    raise RuntimeError(
        "The database has no " + ", ".join(missing) + " table(s), so migrations have not run "
        "against it. Resolved database URL: " + str(engine.url).split("@")[-1]
        + ". Tables present: " + (", ".join(sorted(tables)) or "none")
        + ". Run 'alembic upgrade head' against that same URL and start again."
    )

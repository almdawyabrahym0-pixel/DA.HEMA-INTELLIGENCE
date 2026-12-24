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

from app.core.config import Settings

VOLUME = Path("/data")


def _data_dir() -> Path:
    return VOLUME if VOLUME.is_dir() else Path(".")


def _log(message: str) -> None:
    # Printed as well as logged: a host's build log is where a person looks first.
    print("[startup] " + message, flush=True)


def prepare(settings: Settings) -> Settings:
    data_dir = _data_dir()
    notes: list[str] = []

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
            settings.public_base_url = "https://" + domain
            notes.append("public address: taken from RAILWAY_PUBLIC_DOMAIN")

    if settings.environment == "production" and not settings.cookie_secure:
        # A production host is reached over HTTPS; keeping the cookie off plain
        # HTTP is the safe default there.
        settings.cookie_secure = True
        notes.append("cookies: secure=true because the environment is production")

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

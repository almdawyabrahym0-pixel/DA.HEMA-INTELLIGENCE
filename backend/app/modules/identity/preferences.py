"""Interface preferences, stored per user."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.audit.service import record_audit
from app.modules.identity.access import Principal
from app.modules.identity.models import UserPreference

LANGUAGES = ("en", "ar")
DATE_FORMATS = ("YYYY-MM-DD", "DD/MM/YYYY", "MM/DD/YYYY", "DD-MM-YYYY")

DEFAULTS = {
    "language": "en",
    # A new account starts in the operator's own timezone: UTC made every
    # export print two hours behind the page (final review, item 2).
    "timezone": "Africa/Cairo",
    "date_format": "YYYY-MM-DD",
    "currency": "",
}


class PreferenceError(ValueError):
    """A value the interface cannot honour."""


def _row(session: Session, user_id) -> UserPreference | None:
    return session.scalar(select(UserPreference).where(UserPreference.user_id == user_id))


def read(session: Session, principal: Principal) -> dict[str, Any]:
    row = _row(session, principal.user_id)
    if row is None:
        return dict(DEFAULTS)
    return {
        "language": row.language,
        "timezone": row.timezone,
        "date_format": row.date_format,
        "currency": row.currency,
    }


def update(session: Session, principal: Principal, values: dict[str, Any]) -> dict[str, Any]:
    language = str(values.get("language", DEFAULTS["language"])).strip().lower()
    if language not in LANGUAGES:
        raise PreferenceError("Language must be one of: " + ", ".join(LANGUAGES) + ".")
    date_format = str(values.get("date_format", DEFAULTS["date_format"])).strip()
    if date_format not in DATE_FORMATS:
        raise PreferenceError("Date format must be one of: " + ", ".join(DATE_FORMATS) + ".")
    timezone = str(values.get("timezone", DEFAULTS["timezone"])).strip() or "UTC"
    if len(timezone) > 64 or "/" not in timezone and timezone != "UTC":
        raise PreferenceError("Timezone must be an IANA name such as Africa/Cairo, or UTC.")
    currency = str(values.get("currency", "")).strip().upper()[:8]

    row = _row(session, principal.user_id)
    if row is None:
        row = UserPreference(user_id=principal.user_id)
        session.add(row)
    row.language = language
    row.timezone = timezone
    row.date_format = date_format
    row.currency = currency
    session.flush()
    record_audit(
        session,
        action="preferences.updated",
        entity_type="user_preference",
        entity_id=row.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"language": language, "date_format": date_format, "currency": currency},
    )
    session.commit()
    return read(session, principal)

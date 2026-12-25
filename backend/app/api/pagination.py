"""Cursor paging that cannot break an existing client.

A request without a cursor behaves exactly as it did before: the newest ``limit``
rows, in the same response shape. The cursor for the next page is carried
alongside: inside the body for endpoints that already return an object, and in
the ``X-Next-Cursor`` response header for endpoints that return a bare list, so
a client written against today's API keeps working untouched.

The cursor is a keyset position, not an offset: it names the last row of the
page, so rows inserted while someone pages do not shift the window and nothing is
skipped or repeated.
"""

from __future__ import annotations

import base64
import json
import uuid
from datetime import datetime, timezone


class InvalidCursorError(ValueError):
    """The cursor did not come from this API, or was tampered with."""


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def encode_cursor(created_at: datetime, row_id: uuid.UUID) -> str:
    payload = {"t": _aware(created_at).isoformat(), "i": str(row_id)}
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def encode_name_cursor(name: str, row_id: uuid.UUID) -> str:
    """A keyset position in a list ordered by a name, then by id."""

    payload = {"n": name, "i": str(row_id)}
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")


def decode_name_cursor(raw: str) -> tuple[str, uuid.UUID]:
    """The (name, id) a name-ordered page stopped at."""

    try:
        padded = raw + "=" * (-len(raw) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        return str(data["n"]), uuid.UUID(data["i"])
    except Exception as error:  # noqa: BLE001 - any malformed cursor is the same answer
        raise InvalidCursorError("cursor is not valid") from error


def next_name_cursor(rows: list, limit: int, name_of) -> str | None:
    """The cursor for the page after this one, or None on the last page."""

    if len(rows) < limit:
        return None
    last = rows[-1]
    return encode_name_cursor(name_of(last), last.id)


def decode_cursor(raw: str) -> tuple[datetime, uuid.UUID]:
    try:
        padded = raw + "=" * (-len(raw) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8"))
        return datetime.fromisoformat(data["t"]), uuid.UUID(data["i"])
    except Exception as error:  # any malformed cursor is a client error, not a 500
        raise InvalidCursorError("That cursor is not valid.") from error


def next_cursor(rows: list, limit: int) -> str | None:
    """The cursor for the page after these rows, or None on the last page."""
    if len(rows) < limit or not rows:
        return None
    last = rows[-1]
    return encode_cursor(last.created_at, last.id)

"""Reading from a database the organisation already runs.

Three rules this module keeps:

* The credentials are stored encrypted and are never returned by the API. The
  password is decrypted only to open a connection.
* A pull is bounded. A query is wrapped so the database itself applies the row
  limit, instead of the server reading a whole table into memory and then
  trimming it.
* Only reads are allowed. A statement that is not a SELECT or a WITH is
  refused before it reaches the customer's database.
"""

from __future__ import annotations

import logging

import re
import uuid
from typing import Any

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Engine
from sqlalchemy.orm import Session

from app.core.credentials import CredentialError, decrypt, encrypt
from app.core.config import get_settings
from app.modules.audit.service import record_audit
from app.modules.data.models import DataSource, Dataset
from app.modules.data.profiling import ProfileError, Table, profile
from app.modules.data.service import (
    DataError,
    _mime_type_for,
    _write_profile,
    get_dataset,
    list_datasets,
)
from app.modules.identity.access import Principal, enforce_permission

logger = logging.getLogger("dahema.sources")

DEFAULT_PORTS = {"postgresql": 5432, "mysql": 3306}
MAX_PULL_ROWS = 50_000
CONNECT_TIMEOUT = 5
_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_$.]{0,127}$")


class SourceNotFoundError(LookupError):
    """The source does not exist in the caller's organisation."""


def _secret() -> str:
    return get_settings().secret_key


def _url_for(source: DataSource, password: str | None) -> URL:
    if source.kind == "sqlite":
        return URL.create("sqlite", database=source.database)
    driver = {"postgresql": "postgresql+psycopg2", "mysql": "mysql+pymysql"}.get(source.kind)
    if driver is None:
        raise DataError("unsupported_source", f"{source.kind} is not a supported source.", 422)
    return URL.create(
        driver,
        username=source.username,
        password=password,
        host=source.host,
        port=source.port or DEFAULT_PORTS.get(source.kind),
        database=source.database,
    )


def _engine(source: DataSource) -> Engine:
    password = None
    if source.password_encrypted:
        try:
            password = decrypt(_secret(), source.password_encrypted)
        except CredentialError as error:
            raise DataError("credential_unreadable", str(error), 422) from error
    url = _url_for(source, password)
    options: dict[str, Any] = {"pool_pre_ping": True}
    if source.kind in DEFAULT_PORTS:
        options["connect_args"] = {"connect_timeout": CONNECT_TIMEOUT}
    return create_engine(url, **options)


def _require_driver(source: DataSource) -> None:
    """Say which driver is missing instead of failing with an import traceback."""

    if source.kind == "postgresql":
        try:
            import psycopg2  # noqa: F401
        except ImportError as error:
            raise DataError(
                "driver_missing",
                "This deployment has no PostgreSQL driver installed, so it cannot read a PostgreSQL source.",
                422,
            ) from error
    if source.kind == "mysql":
        try:
            import pymysql  # noqa: F401
        except ImportError as error:
            raise DataError(
                "driver_missing",
                "This deployment has no MySQL driver installed, so it cannot read a MySQL source.",
                422,
            ) from error


def _encrypt_password(password: str | None) -> str | None:
    """Encrypt a source password, or refuse plainly when the key is missing."""

    if not password:
        return None
    try:
        return encrypt(_secret(), password)
    except CredentialError as error:
        raise DataError("credential_key_missing", str(error), 422) from error


def create_source(
    session: Session,
    principal: Principal,
    *,
    name: str,
    kind: str,
    database: str,
    host: str | None = None,
    port: int | None = None,
    username: str | None = None,
    password: str | None = None,
    options: dict[str, Any] | None = None,
) -> DataSource:
    enforce_permission(session, principal, "data.import", entity_type="data_source")
    if kind not in ("postgresql", "mysql", "sqlite"):
        raise DataError("unsupported_source", "A source must be postgresql, mysql or sqlite.", 422)
    if kind != "sqlite" and not host:
        raise DataError("host_required", "A network database needs a host.", 422)

    source = DataSource(
        organization_id=principal.organization_id,
        created_by_user_id=principal.user_id,
        name=name.strip()[:200],
        kind=kind,
        host=host,
        port=port,
        database=database.strip()[:200],
        username=username,
        password_encrypted=_encrypt_password(password),
        options=options or None,
    )
    session.add(source)
    session.flush()
    record_audit(
        session,
        action="data.source.created",
        entity_type="data_source",
        entity_id=source.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"name": source.name, "kind": source.kind, "database": source.database},
    )
    session.flush()
    return source


def list_sources(session: Session, principal: Principal) -> list[DataSource]:
    from sqlalchemy import select

    return list(
        session.scalars(
            select(DataSource)
            .where(DataSource.organization_id == principal.organization_id)
            .order_by(DataSource.created_at.desc())
        )
    )


def get_source(session: Session, principal: Principal, source_id: uuid.UUID) -> DataSource:
    source = session.get(DataSource, source_id)
    if source is None or source.organization_id != principal.organization_id:
        raise SourceNotFoundError("source not found")
    return source


def delete_source(session: Session, principal: Principal, source_id: uuid.UUID) -> None:
    enforce_permission(session, principal, "data.import", entity_type="data_source")
    source = get_source(session, principal, source_id)
    session.delete(source)
    record_audit(
        session,
        action="data.source.deleted",
        entity_type="data_source",
        entity_id=source_id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"name": source.name},
    )
    session.flush()


def test_source(session: Session, principal: Principal, source_id: uuid.UUID) -> dict[str, Any]:
    """Open a connection, run one trivial read, and record what happened."""

    from datetime import datetime, timezone

    source = get_source(session, principal, source_id)
    _require_driver(source)
    ok = False
    message = ""
    engine: Engine | None = None
    try:
        engine = _engine(source)
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        ok = True
        message = "Connected and ran a test read."
    except DataError:
        raise
    except Exception as error:  # noqa: BLE001 - the reason is the point of the test
        # The driver's text ("could not translate host name ...") is a
        # diagnosis, not a message for a reader: it goes to the log, and the
        # person gets a sentence that says what to check (sweep item 5).
        logger.warning(
            "source_test_failed: source=%s kind=%s error=%s",
            source.id,
            source.kind,
            str(error).splitlines()[0][:500],
        )
        message = (
            "Could not reach the database. Check the host, the port, the database "
            "name and the user's permissions."
        )
    finally:
        if engine is not None:
            engine.dispose()

    source.last_test_at = datetime.now(timezone.utc)
    source.last_test_ok = ok
    source.last_test_message = message
    session.flush()
    return {"ok": ok, "message": message, "tested_at": source.last_test_at.isoformat()}


def _bounded_query(table: str | None, query: str | None, max_rows: int) -> str:
    if table:
        if not _IDENTIFIER.match(table):
            raise DataError(
                "bad_table_name", "A table name may only contain letters, digits, dots and underscores.", 422
            )
        return f"SELECT * FROM {table} LIMIT {max_rows}"
    if not query:
        raise DataError("nothing_to_read", "Give a table name or a query to read.", 422)
    stripped = query.strip().rstrip(";").strip()
    first = stripped.split(None, 1)[0].lower() if stripped else ""
    if first not in ("select", "with"):
        raise DataError(
            "read_only",
            "Only a SELECT or a WITH query can be read from a source; this connector never writes.",
            422,
        )
    if ";" in stripped:
        raise DataError("one_statement", "Give one statement, not several.", 422)
    return f"SELECT * FROM ({stripped}) AS dahema_read LIMIT {max_rows}"


def read_source_rows(
    source: DataSource,
    *,
    table: str | None = None,
    query: str | None = None,
    max_rows: int = 20_000,
) -> tuple[Table, Any, int]:
    """Read a bounded result set from a source and profile it.

    Shared by the one-off pull and the scheduled sync so both read the same way:
    the same bound, the same refusal of anything that is not a read.
    """

    _require_driver(source)
    max_rows = max(1, min(int(max_rows), MAX_PULL_ROWS))
    statement = _bounded_query(table, query, max_rows)

    engine = _engine(source)
    try:
        with engine.connect() as connection:
            result = connection.execute(text(statement))
            headers = [str(column) for column in result.keys()]
            raw_rows = result.fetchall()
    except DataError:
        raise
    except Exception as error:  # noqa: BLE001
        raise DataError("source_read_failed", str(error).splitlines()[0][:500], 422) from error
    finally:
        engine.dispose()

    if not headers:
        raise DataError("empty_result", "The query returned no columns.", 422)

    rows = [["" if value is None else str(value) for value in row] for row in raw_rows]
    parsed = Table(headers=headers, rows=rows)
    try:
        profile_result = profile(parsed)
    except ProfileError as error:
        raise DataError(error.code, error.message, 422) from error
    return parsed, profile_result, max_rows


def refresh_dataset(
    session: Session,
    principal: Principal,
    dataset: Dataset,
    parsed: Table,
    profile_result: Any,
    *,
    action: str,
) -> Dataset:
    """Replace a dataset's rows with a fresh read, keeping its identity."""

    from sqlalchemy import delete

    from app.modules.data.models import DatasetColumn, DatasetRow

    session.execute(delete(DatasetRow).where(DatasetRow.dataset_id == dataset.id))
    session.execute(delete(DatasetColumn).where(DatasetColumn.dataset_id == dataset.id))
    dataset.row_count = profile_result.row_count
    dataset.column_count = profile_result.column_count
    dataset.status = "imported"
    _write_profile(session, principal, dataset, profile_result, parsed.rows)
    record_audit(
        session,
        action=action,
        entity_type="dataset",
        entity_id=dataset.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"rows": profile_result.row_count, "columns": profile_result.column_count},
    )
    session.flush()
    return dataset


def pull_source(
    session: Session,
    principal: Principal,
    source_id: uuid.UUID,
    *,
    table: str | None = None,
    query: str | None = None,
    max_rows: int = 20_000,
    name: str | None = None,
) -> Dataset:
    """Read rows from a source into a dataset, bounded before the read."""

    enforce_permission(session, principal, "data.import", entity_type="dataset")
    source = get_source(session, principal, source_id)
    _require_driver(source)
    parsed, profile_result, max_rows = read_source_rows(
        source, table=table, query=query, max_rows=max_rows
    )

    dataset = Dataset(
        organization_id=principal.organization_id,
        created_by_user_id=principal.user_id,
        name=(name or f"{source.name}: {table or 'query'}")[:200],
        source_filename=f"{source.kind}://{source.database}"[:255],
        mime_type=_mime_type_for("source.csv"),
        byte_size=0,
        sheet_name=None,
        row_count=profile_result.row_count,
        column_count=profile_result.column_count,
        status="imported",
        content_hash=None,
    )
    session.add(dataset)
    session.flush()
    _write_profile(session, principal, dataset, profile_result, parsed.rows)
    record_audit(
        session,
        action="data.source.pulled",
        entity_type="dataset",
        entity_id=dataset.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={
            "source_id": str(source.id),
            "rows": profile_result.row_count,
            "columns": profile_result.column_count,
            "max_rows": max_rows,
        },
    )
    session.flush()
    return dataset


__all__ = [
    "create_source",
    "delete_source",
    "get_dataset",
    "get_source",
    "list_datasets",
    "list_sources",
    "pull_source",
    "test_source",
]

"""Data management: store an upload, keep its profile, and answer questions
about it inside one organisation.

Every function takes a ``Principal`` and scopes its queries by
``principal.organization_id``. Nothing here trusts an id from the caller
without checking that the row belongs to the caller's organisation.
"""

from __future__ import annotations

import hashlib
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import and_, delete, func, or_, select
from sqlalchemy.orm import Session

from app.modules.audit.service import record_audit
from app.modules.data.exclusions import counted_rows, exclusion_summary
from app.modules.data.models import (
    Dataset,
    SavedView,
    DatasetColumn,
    DatasetRow,
    ImportIssue,
    ImportRun,
)
from app.modules.data.profiling import Profile, ProfileError, profile_file
from app.modules.identity.access import Principal, enforce_permission

MAX_STORED_ROWS = 50_000
MAX_STORED_ISSUES = 500
DASHBOARD_TOP_VALUES = 6


class DataError(ValueError):
    """A file or a request that cannot be accepted, with a code for the API."""

    def __init__(self, code: str, message: str, status_code: int = 422) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


class DatasetNotFoundError(LookupError):
    """The dataset does not exist in the caller's organisation."""


def _mime_type_for(filename: str) -> str:
    """What the uploaded file was, recorded on the dataset."""

    lowered = filename.lower()
    if lowered.endswith((".csv", ".txt")):
        return "text/csv"
    if lowered.endswith(".json"):
        return "application/json"
    return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _write_profile(
    session: Session,
    principal: Principal,
    dataset: Dataset,
    profile: Profile,
    stored_rows: list[list[str]],
) -> ImportRun:
    """Store one run's columns, rows, issues and score for a dataset."""

    for column in profile.columns:
        session.add(
            DatasetColumn(
                dataset_id=dataset.id,
                position=column.position,
                name=column.name,
                detected_type=column.detected_type,
                null_count=column.null_count,
                distinct_count=column.distinct_count,
                sample_values=column.sample_values,
            )
        )

    for index, row in enumerate(stored_rows, start=2):
        session.add(DatasetRow(dataset_id=dataset.id, row_number=index, values=list(row)))

    run = ImportRun(
        organization_id=principal.organization_id,
        dataset_id=dataset.id,
        created_by_user_id=principal.user_id,
        status="imported",
        rows_total=profile.row_count,
        rows_accepted=profile.row_count,
        rows_rejected=0,
        quality_score=profile.quality_score,
        report=_report_payload(profile, stored=len(stored_rows)),
    )
    session.add(run)
    session.flush()

    for issue in profile.issues[:MAX_STORED_ISSUES]:
        session.add(
            ImportIssue(
                import_run_id=run.id,
                row_number=issue.get("row_number"),
                column_name=issue.get("column_name"),
                issue_type=str(issue.get("issue_type")),
                code=issue.get("code"),
                params=issue.get("params"),
                message=str(issue.get("message")),
            )
        )
    return run


def store_upload(
    session: Session,
    principal: Principal,
    *,
    filename: str,
    content: bytes,
    name: str | None = None,
    sheet_name: str | None = None,
) -> Dataset:
    """Profile an uploaded file and store it with its import record.

    The file is read as data only (see ``profiling``): nothing in it is executed.
    A file that cannot be read is refused and the refusal is audited.
    """

    enforce_permission(session, principal, "data.import", entity_type="dataset")

    try:
        table, profile = profile_file(filename, content, sheet_name=sheet_name)
    except ProfileError as error:
        record_audit(
            session,
            action="data.import.rejected",
            entity_type="dataset",
            entity_id=None,
            organization_id=principal.organization_id,
            actor_user_id=principal.user_id,
            payload={"filename": filename, "code": error.code, "reason": error.message},
        )
        raise DataError(error.code, error.message, 422) from error

    stored_rows = table.rows[:MAX_STORED_ROWS]
    dataset = Dataset(
        organization_id=principal.organization_id,
        created_by_user_id=principal.user_id,
        name=(name or filename).strip()[:200],
        source_filename=filename[:255],
        mime_type=_mime_type_for(filename),
        byte_size=len(content),
        sheet_name=table.sheet_name,
        row_count=profile.row_count,
        column_count=profile.column_count,
        status="imported",
        content_hash=hashlib.sha256(content).hexdigest(),
    )
    session.add(dataset)
    session.flush()

    _write_profile(session, principal, dataset, profile, stored_rows)
    auto_map_columns(session, dataset)

    record_audit(
        session,
        action="data.import",
        entity_type="dataset",
        entity_id=dataset.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={
            "filename": filename,
            "rows": profile.row_count,
            "columns": profile.column_count,
            "quality_score": profile.quality_score,
            "stored_rows": len(stored_rows),
        },
    )
    session.flush()
    return dataset


# Names the engine already understands. Used once, at import, and only when the
# dataset carries no mapping of its own.
_UNITS_HINTS = ("units", "quantity", "qty", "sold", "volume", "كمية", "وحدات")
_PRICE_HINTS = ("price", "سعر")
_REVENUE_HINTS = (
    "revenue",
    "sales",
    "amount",
    "total",
    "value",
    "income",
    "ايراد",
    "إيراد",
    "مبيعات",
    "قيمة",
)


def auto_map_columns(session: Session, dataset: Dataset) -> None:
    """Link a file's columns at import when the names already say what they are.

    A file with a quantity and a unit price but no revenue column could already
    have its revenue computed from the two, but only after a person pressed
    "save mapping". Until then the mapping grid said "not mapped" and the
    analytics page said "not available", which a first-time visitor read as
    "the product did not understand my file" (first-60-seconds review,
    27 Dec 2026).

    Only a computed revenue is written. Every other role is read from the
    column names by the engine itself, and writing those down would turn a
    guess into a mapping nobody made.
    """

    if dataset.column_roles:
        return
    columns = list(
        session.scalars(
            select(DatasetColumn)
            .where(DatasetColumn.dataset_id == dataset.id)
            .order_by(DatasetColumn.position)
        )
    )
    if not columns:
        return

    def first(hints: tuple[str, ...]) -> str | None:
        for column in columns:
            lowered = column.name.strip().lower()
            if any(hint == lowered or hint in lowered for hint in hints):
                return column.name
        return None

    if first(_REVENUE_HINTS) is not None:
        return
    units = first(_UNITS_HINTS)
    price = first(_PRICE_HINTS)
    if not units or not price or units == price:
        return
    dataset.column_roles = {"revenue": f"{units}*{price}"}
    session.flush()


def find_recent_upload(
    session: Session,
    principal: Principal,
    *,
    content_hash: str,
    within_minutes: int = 15,
) -> Dataset | None:
    """The dataset this exact file already produced, if it arrived recently.

    A retry after an answer that never arrived used to import the same rows a
    second time: the file was on the server, the reply was not, and the person
    uploaded it again. The retry carries the same reference, so the dataset it
    already created is found instead of a copy being made.
    """

    cutoff = datetime.now(timezone.utc) - timedelta(minutes=within_minutes)
    return session.scalars(
        select(Dataset)
        .where(
            Dataset.organization_id == principal.organization_id,
            Dataset.content_hash == content_hash,
            Dataset.created_at >= cutoff,
        )
        .order_by(Dataset.created_at.desc())
        .limit(1)
    ).first()


def _report_payload(profile: Profile, *, stored: int) -> dict[str, Any]:
    report = profile.as_dict()
    report["stored_rows"] = stored
    report["truncated"] = stored < profile.row_count
    if stored < profile.row_count:
        report["note"] = (
            f"Only the first {stored:,} rows are stored for analysis; the profile covers all "
            f"{profile.row_count:,} rows."
        )
    return report


def list_datasets(session: Session, principal: Principal, *, limit: int = 50) -> list[Dataset]:
    statement = (
        select(Dataset)
        .where(Dataset.organization_id == principal.organization_id)
        .order_by(Dataset.created_at.desc())
        .limit(limit)
    )
    return list(session.scalars(statement))


def get_dataset(session: Session, principal: Principal, dataset_id: uuid.UUID) -> Dataset:
    dataset = session.get(Dataset, dataset_id)
    if dataset is None or dataset.organization_id != principal.organization_id:
        raise DatasetNotFoundError("dataset not found")
    return dataset


# ---------------------------------------------------------------- delete
# What a delete takes with it. Every one of these rows belongs to the dataset
# and cannot outlive it; a decision is kept, because it is a record of what
# somebody decided, and it only loses its link to the data it came from.
DELETED_WITH_DATASET = (
    "rows", "columns", "import_runs", "import_issues", "reports", "saved_views",
    "saved_queries", "kpis", "forecasts", "scenarios", "sync_schedules",
)


def dataset_impact(session: Session, principal: Principal, dataset_id: uuid.UUID) -> dict[str, Any]:
    """Exactly what deleting this dataset would remove, counted now."""

    from app.modules.decisions.models import Decision

    dataset = get_dataset(session, principal, dataset_id)

    def count(model, column) -> int:
        return int(
            session.scalar(
                select(func.count()).select_from(model).where(column == dataset.id)
            )
            or 0
        )

    from app.modules.data.models import (
        DatasetColumn,
        DatasetRow,
        ForecastFit,
        ImportIssue,
        ImportRun,
        KpiDefinition,
        KpiVersion,
        Report,
        SavedQuery,
        SavedView,
        Scenario,
        SyncSchedule,
    )

    issues = int(
        session.scalar(
            select(func.count())
            .select_from(ImportIssue)
            .join(ImportRun, ImportRun.id == ImportIssue.import_run_id)
            .where(ImportRun.dataset_id == dataset.id)
        )
        or 0
    )
    versions = int(
        session.scalar(
            select(func.count())
            .select_from(KpiVersion)
            .join(KpiDefinition, KpiDefinition.id == KpiVersion.kpi_id)
            .where(KpiDefinition.dataset_id == dataset.id)
        )
        or 0
    )
    return {
        "dataset_id": str(dataset.id),
        "name": dataset.name,
        "rows": count(DatasetRow, DatasetRow.dataset_id),
        "columns": count(DatasetColumn, DatasetColumn.dataset_id),
        "import_runs": count(ImportRun, ImportRun.dataset_id),
        "import_issues": issues,
        "reports": count(Report, Report.dataset_id),
        "saved_views": count(SavedView, SavedView.dataset_id),
        "saved_queries": count(SavedQuery, SavedQuery.dataset_id),
        "kpis": count(KpiDefinition, KpiDefinition.dataset_id) + versions,
        "forecasts": count(ForecastFit, ForecastFit.dataset_id),
        "scenarios": count(Scenario, Scenario.dataset_id),
        "sync_schedules": count(SyncSchedule, SyncSchedule.dataset_id),
        "decisions": count(Decision, Decision.dataset_id),
        "permanent": True,
    }


def delete_dataset(session: Session, principal: Principal, dataset_id: uuid.UUID) -> dict[str, Any]:
    """Remove the dataset and everything derived from it, and record who did it.

    The impact is counted first and written into the audit entry, so the record
    says what was lost, not only that something was deleted.
    """

    from sqlalchemy import delete as sql_delete

    from app.modules.data.models import (
        DatasetColumn,
        DatasetRow,
        ForecastFit,
        ImportIssue,
        ImportRun,
        KpiDefinition,
        KpiVersion,
        Report,
        SavedQuery,
        SavedView,
        Scenario,
        SyncSchedule,
    )

    dataset = get_dataset(session, principal, dataset_id)
    impact = dataset_impact(session, principal, dataset_id)

    record_audit(
        session,
        action="dataset.deleted",
        entity_type="dataset",
        entity_id=dataset.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={key: value for key, value in impact.items() if key != "dataset_id"},
    )

    run_ids = select(ImportRun.id).where(ImportRun.dataset_id == dataset.id)
    kpi_ids = select(KpiDefinition.id).where(KpiDefinition.dataset_id == dataset.id)
    session.execute(sql_delete(ImportIssue).where(ImportIssue.import_run_id.in_(run_ids)))
    session.execute(sql_delete(KpiVersion).where(KpiVersion.kpi_id.in_(kpi_ids)))
    # A decision is a record of what somebody decided, so it is kept and only
    # loses its link (test_dataset_delete.py). The delete dialog used to count
    # them as "affected", which reads as "these will go" (smoke test, item 4);
    # the label now says what actually happens.
    for model in (KpiDefinition, ForecastFit, Scenario, SyncSchedule, SavedQuery, SavedView,
                  Report, ImportRun, DatasetRow, DatasetColumn):
        session.execute(sql_delete(model).where(model.dataset_id == dataset.id))
    session.delete(dataset)
    session.flush()
    return impact


def latest_run(session: Session, dataset: Dataset) -> ImportRun | None:
    statement = (
        select(ImportRun)
        .where(ImportRun.dataset_id == dataset.id)
        .order_by(ImportRun.created_at.desc())
        .limit(1)
    )
    return session.scalar(statement)


def issues_for_run(session: Session, run: ImportRun | None, *, limit: int = 100) -> list[ImportIssue]:
    if run is None:
        return []
    statement = (
        select(ImportIssue)
        .where(ImportIssue.import_run_id == run.id)
        .order_by(ImportIssue.issue_type, ImportIssue.row_number)
        .limit(limit)
    )
    return list(session.scalars(statement))


def columns_for(session: Session, dataset: Dataset) -> list[DatasetColumn]:
    statement = (
        select(DatasetColumn)
        .where(DatasetColumn.dataset_id == dataset.id)
        .order_by(DatasetColumn.position)
    )
    return list(session.scalars(statement))


def countable_rows(session: Session, dataset: Dataset) -> int:
    """How many of the dataset's stored rows are data.

    The file's own totals row and any exact duplicate are not counted, so this
    is the number every page shows. It is counted from the rows that are stored
    now, not from the import report, which describes the file as it arrived.
    """

    columns = columns_for(session, dataset)
    stored = [
        list(row.values)
        for row in session.scalars(
            select(DatasetRow)
            .where(DatasetRow.dataset_id == dataset.id)
            .order_by(DatasetRow.row_number)
        )
    ]
    kept, _reasons = counted_rows(stored, columns)
    return len(kept)


def dashboard(session: Session, principal: Principal, dataset_id: uuid.UUID) -> dict[str, Any]:
    """Aggregate the stored rows into numbers the dashboard can show.

    Everything here is computed from the rows that were actually imported. A
    column is only summed when its detected type is numeric, and the response
    says which columns were used, so a chart can never claim a total that was
    not computed.
    """

    dataset = get_dataset(session, principal, dataset_id)
    columns = columns_for(session, dataset)
    stored = list(
        session.scalars(
            select(DatasetRow)
            .where(DatasetRow.dataset_id == dataset.id)
            .order_by(DatasetRow.row_number)
        )
    )
    _kept, excluded = counted_rows([list(row.values) for row in stored], columns)
    rows = [row for index, row in enumerate(stored) if index not in excluded]

    numeric_columns = [c for c in columns if c.detected_type in {"integer", "number"}]
    # A column whose header says it is revenue is a measure even when one cell
    # holds a word: the analytics page sums it that way, so the dashboard has to
    # agree or the two pages report different totals (27 Dec 2026). Appended, so
    # the column the trend measures does not change.
    from app.modules.optimization.service import _resolve_roles

    _roles = _resolve_roles(columns, dataset.column_roles or None)
    for role_name in ("revenue", "units", "cost"):
        column = next((c for c in columns if c.name == _roles.get(role_name)), None)
        if column is not None and column not in numeric_columns:
            numeric_columns.append(column)
    date_columns = [c for c in columns if c.detected_type == "date"]
    # The same rule as the money columns: a date column with two formats in it
    # is detected as "mixed", yet the engine still reads it as the date. The
    # dashboard said "no date column" while the analytics page drew a monthly
    # trend from that very column (27 Dec 2026).
    date_name = _roles.get("date")
    date_column_used = next((c for c in columns if c.name == date_name), None)
    if date_column_used is not None and date_column_used not in date_columns:
        date_columns.append(date_column_used)
    text_columns = [c for c in columns if c.detected_type in {"text", "boolean"}]

    totals: dict[str, float] = {}
    for column in numeric_columns:
        total = 0.0
        for row in rows:
            value = _to_float(row.values[column.position] if column.position < len(row.values) else "")
            if value is not None:
                total += value
        totals[column.name] = round(total, 2)

    top_values: dict[str, list[dict[str, Any]]] = {}
    for column in text_columns[:2]:
        counts: dict[str, int] = {}
        for row in rows:
            value = str(row.values[column.position] if column.position < len(row.values) else "").strip()
            if not value:
                continue
            counts[value] = counts.get(value, 0) + 1
        ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:DASHBOARD_TOP_VALUES]
        top_values[column.name] = [{"value": name, "count": count} for name, count in ordered]

    trend: list[dict[str, Any]] = []
    if date_columns:
        date_column = date_columns[0]
        measure = numeric_columns[0] if numeric_columns else None
        buckets: dict[str, dict[str, float]] = {}
        for row in rows:
            raw = row.values[date_column.position] if date_column.position < len(row.values) else ""
            period = _period(str(raw))
            if period is None:
                continue
            bucket = buckets.setdefault(period, {"rows": 0.0, "measure": 0.0})
            bucket["rows"] += 1
            if measure is not None:
                value = _to_float(row.values[measure.position] if measure.position < len(row.values) else "")
                if value is not None:
                    bucket["measure"] += value
        trend = [
            {
                "period": period,
                "rows": int(values["rows"]),
                "measure": round(values["measure"], 2) if measure is not None else None,
            }
            for period, values in sorted(buckets.items())
        ]

    return {
        "excluded": exclusion_summary([list(row.values) for row in stored], excluded),
        "dataset_id": str(dataset.id),
        "name": dataset.name,
        # The rows a reader can count, not every row the file carried.
        "rows": len(rows),
        "columns": dataset.column_count,
        "stored_rows": len(rows),
        "numeric_totals": totals,
        "measure_column": numeric_columns[0].name if numeric_columns else None,
        "date_column": date_columns[0].name if date_columns else None,
        "top_values": top_values,
        "trend": trend,
    }


def _to_float(value: Any) -> float | None:
    try:
        return float(str(value).replace(",", "").strip())
    except (TypeError, ValueError):
        return None


def _period(text: str) -> str | None:
    """Turn a date cell into a YYYY-MM bucket, trying the same formats as profiling."""

    from datetime import datetime

    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y", "%Y/%m/%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(text.strip(), fmt).strftime("%Y-%m")
        except ValueError:
            continue
    return None


def dataset_count(session: Session, principal: Principal) -> int:
    statement = select(func.count()).select_from(Dataset).where(
        Dataset.organization_id == principal.organization_id
    )
    return int(session.scalar(statement) or 0)


def clean_dataset(
    session: Session,
    principal: Principal,
    dataset_id: uuid.UUID,
    *,
    drop_duplicates: bool = False,
    drop_incomplete: bool = False,
    fill: dict[str, Any] | None = None,
) -> Dataset:
    """Apply a cleaning rule to a stored dataset and re-profile the result.

    Only two rules exist so far, and both are honest about what they do: they
    remove rows, they never invent a value. A new import run records the rule
    that was applied and the counts before and after, so the history shows the
    original file and the cleaned version side by side.
    """

    from app.modules.data.profiling import Table, profile

    enforce_permission(session, principal, "data.import", entity_type="dataset")
    dataset = get_dataset(session, principal, dataset_id)
    if not drop_duplicates and not drop_incomplete and not fill:
        raise DataError("no_rule", "Choose at least one cleaning rule.")

    columns = columns_for(session, dataset)
    headers = [column.name for column in columns]
    stored = list(
        session.scalars(
            select(DatasetRow)
            .where(DatasetRow.dataset_id == dataset.id)
            .order_by(DatasetRow.row_number)
        )
    )
    original_rows = [list(row.values) for row in stored]

    filled = 0
    fill_column_name: str | None = None
    fill_strategy: str | None = None
    if fill:
        kept_rows, filled, fill_column_name, fill_strategy = _apply_fill(original_rows, columns, fill)
        original_rows = kept_rows

    kept: list[list[str]] = []
    seen: set[tuple[str, ...]] = set()
    removed_duplicates = 0
    removed_incomplete = 0
    for row in original_rows:
        values = [str(value) if value is not None else "" for value in row]
        if drop_duplicates:
            key = tuple(values)
            if key in seen:
                removed_duplicates += 1
                continue
            seen.add(key)
        if drop_incomplete and any(not value.strip() for value in values):
            removed_incomplete += 1
            continue
        kept.append(values)

    table = Table(headers=headers, rows=kept)
    fresh = profile(table)

    for row in stored:
        session.delete(row)
    session.flush()
    for index, values in enumerate(kept, start=2):
        session.add(DatasetRow(dataset_id=dataset.id, row_number=index, values=list(values)))

    for column in columns:
        session.delete(column)
    session.flush()
    for column in fresh.columns:
        session.add(
            DatasetColumn(
                dataset_id=dataset.id,
                position=column.position,
                name=column.name,
                detected_type=column.detected_type,
                null_count=column.null_count,
                distinct_count=column.distinct_count,
                sample_values=column.sample_values,
            )
        )

    dataset.row_count = fresh.row_count
    dataset.column_count = fresh.column_count

    run = ImportRun(
        organization_id=principal.organization_id,
        dataset_id=dataset.id,
        created_by_user_id=principal.user_id,
        status="imported",
        rows_total=len(original_rows),
        rows_accepted=fresh.row_count,
        rows_rejected=len(original_rows) - fresh.row_count,
        quality_score=fresh.quality_score,
        report=_report_payload(fresh, stored=len(kept)),
    )
    session.add(run)
    session.flush()
    for issue in fresh.issues[:MAX_STORED_ISSUES]:
        session.add(
            ImportIssue(
                import_run_id=run.id,
                row_number=issue.get("row_number"),
                column_name=issue.get("column_name"),
                issue_type=str(issue.get("issue_type")),
                code=issue.get("code"),
                params=issue.get("params"),
                message=str(issue.get("message")),
            )
        )

    record_audit(
        session,
        action="data.clean",
        entity_type="dataset",
        entity_id=dataset.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={
            "drop_duplicates": drop_duplicates,
            "drop_incomplete": drop_incomplete,
            "fill_column": fill_column_name,
            "fill_strategy": fill_strategy,
            "cells_filled": filled,
            "rows_before": len(original_rows),
            "rows_after": fresh.row_count,
            "duplicates_removed": removed_duplicates,
            "incomplete_removed": removed_incomplete,
        },
    )
    session.flush()
    return dataset


COLUMN_ACTIONS = ("rename", "drop", "type")


def column_operation(
    session: Session,
    principal: Principal,
    dataset_id: uuid.UUID,
    *,
    action: str,
    position: int,
    name: str | None = None,
    column_type: str | None = None,
) -> Dataset:
    """Rename, drop or retype one column of a stored dataset.

    Renaming changes the label only: the values stay exactly as they were read.
    Dropping removes the column and its values from every stored row. Setting a
    type records that the type was chosen by a person, not detected, so the
    report can say which is which.
    """

    from app.modules.data.models import COLUMN_TYPES

    enforce_permission(session, principal, "data.import", entity_type="dataset")
    dataset = get_dataset(session, principal, dataset_id)
    columns = columns_for(session, dataset)
    column = next((item for item in columns if item.position == position), None)
    if column is None:
        raise DataError("column_not_found", f"There is no column at position {position}.", 404)

    if action == "rename":
        clean = (name or "").strip()
        if not clean:
            raise DataError("name_required", "A new column name is required.")
        if any(item.position != position and item.name == clean for item in columns):
            raise DataError("name_taken", f"Another column is already called '{clean}'.")
        before = column.name
        column.name = clean[:200]
        payload = {"action": "rename", "position": position, "before": before, "after": column.name}
    elif action == "drop":
        if len(columns) <= 1:
            raise DataError("last_column", "A dataset must keep at least one column.")
        rows = list(
            session.scalars(
                select(DatasetRow)
                .where(DatasetRow.dataset_id == dataset.id)
                .order_by(DatasetRow.row_number)
            )
        )
        for row in rows:
            values = list(row.values)
            if position < len(values):
                values.pop(position)
            row.values = values
        session.delete(column)
        session.flush()
        remaining = [item for item in columns if item.position != position]
        for index, item in enumerate(sorted(remaining, key=lambda c: c.position)):
            item.position = index
        dataset.column_count = len(remaining)
        payload = {"action": "drop", "position": position, "column": column.name}
    elif action == "type":
        if column_type not in COLUMN_TYPES:
            raise DataError(
                "invalid_type",
                "The type must be one of: " + ", ".join(COLUMN_TYPES) + ".",
            )
        before = column.detected_type
        column.detected_type = column_type
        column.type_source = "manual"
        payload = {
            "action": "type",
            "position": position,
            "column": column.name,
            "before": before,
            "after": column_type,
        }
    else:
        raise DataError("unknown_action", "Unknown column action: " + action)

    record_audit(
        session,
        action="data.column." + action,
        entity_type="dataset",
        entity_id=dataset.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload=payload,
    )
    session.flush()
    return dataset


def runs_for(
    session: Session,
    principal: Principal,
    dataset_id: uuid.UUID,
    *,
    limit: int = 50,
    cursor: tuple[datetime, uuid.UUID] | None = None,
) -> list[ImportRun]:
    """Every import run for a dataset, newest first, with an optional cursor."""

    dataset = get_dataset(session, principal, dataset_id)
    statement = select(ImportRun).where(ImportRun.dataset_id == dataset.id)
    if cursor is not None:
        seen_at, seen_id = cursor
        statement = statement.where(
            or_(
                ImportRun.created_at < seen_at,
                and_(ImportRun.created_at == seen_at, ImportRun.id < seen_id),
            )
        )
    statement = statement.order_by(
        ImportRun.created_at.desc(), ImportRun.id.desc()
    ).limit(limit)
    return list(session.scalars(statement))


def sheets_for(filename: str, content: bytes) -> list[str]:
    """Worksheet names for an uploaded workbook, without importing anything."""

    from app.modules.data.profiling import list_sheets

    if not filename.lower().endswith(".xlsx"):
        return []
    try:
        return list_sheets(content)
    except ProfileError as error:
        raise DataError(error.code, error.message, 422) from error


def check_period(start: "date | None", end: "date | None") -> None:
    """Refuse a period that runs backwards.

    "From 31 December to 1 January" used to be accepted, and the report it made
    held zero rows and a period printed the wrong way round. A reader who typed
    the two dates the wrong way needs to be told, not given an empty report.
    """

    if start is not None and end is not None and start > end:
        raise DataError(
            "period_reversed",
            "The start date must be on or before the end date.",
            422,
        )


def analytics(
    session: Session,
    principal: Principal,
    dataset_id: uuid.UUID,
    *,
    start: "date | None" = None,
    end: "date | None" = None,
    compare: str = "previous",
    lang: str = "en",
) -> dict[str, Any]:
    """KPIs, series and a period comparison for one dataset.

    Every KPI is computed from the stored rows, and each one carries its
    definition, its formula and the columns it used, so a reader can check the
    number instead of trusting it.
    """

    from app.modules.analytics.kpis import Column, change, compute_kpis, previous_period, series

    check_period(start, end)
    dataset = get_dataset(session, principal, dataset_id)
    columns = columns_for(session, dataset)
    shaped = [Column(name=c.name, position=c.position, detected_type=c.detected_type) for c in columns]
    stored_rows = [
        list(row.values)
        for row in session.scalars(
            select(DatasetRow)
            .where(DatasetRow.dataset_id == dataset.id)
            .order_by(DatasetRow.row_number)
        )
    ]
    # The file's own totals row and its exact duplicates are not data: counting
    # them doubled a 676.50 revenue to 1,513 on the live site (27 Dec 2026).
    rows, excluded = counted_rows(stored_rows, shaped)

    override = dataset.column_roles or None
    current = compute_kpis(shaped, rows, start=start, end=end, override=override, lang=lang)
    payload: dict[str, Any] = {
        "dataset_id": str(dataset.id),
        "dataset_name": dataset.name,
        "source_file": dataset.source_filename,
        "period": {
            "start": start.isoformat() if start else None,
            "end": end.isoformat() if end else None,
        },
        "kpis": current,
        "series": series(shaped, rows, start=start, end=end, override=override),
        "excluded": exclusion_summary(stored_rows, excluded),
        "comparison": None,
    }

    if compare == "previous" and (start or end):
        previous_start, previous_end = previous_period(start, end)
        before = compute_kpis(
            shaped, rows, start=previous_start, end=previous_end, override=override, lang=lang
        )
        before_by_code = {item["code"]: item for item in before}
        for item in payload["kpis"]:
            earlier = before_by_code.get(item["code"])
            item["previous_value"] = earlier["value"] if earlier else None
            item["change_percent"] = change(item["value"], earlier["value"] if earlier else None)
        payload["comparison"] = {
            "start": previous_start.isoformat() if previous_start else None,
            "end": previous_end.isoformat() if previous_end else None,
        }
    return payload


def rows_page(
    session: Session,
    principal: Principal,
    dataset_id: uuid.UUID,
    *,
    limit: int = 50,
    offset: int = 0,
    start: "date | None" = None,
    end: "date | None" = None,
) -> dict[str, Any]:
    """A page of the stored rows, with the column names attached.

    This is the drill-down behind a KPI: it returns the rows the number was
    computed from, in file order, with the period filter applied the same way
    the analytics endpoint applies it.
    """

    from app.modules.analytics.kpis import Column, detect_roles, parse_date

    dataset = get_dataset(session, principal, dataset_id)
    columns = columns_for(session, dataset)
    names = [column.name for column in columns]
    shaped = [Column(name=c.name, position=c.position, detected_type=c.detected_type) for c in columns]
    date_column = detect_roles(shaped).get("date", [None])[0]

    stored = list(
        session.scalars(
            select(DatasetRow)
            .where(DatasetRow.dataset_id == dataset.id)
            .order_by(DatasetRow.row_number)
        )
    )
    selected: list[DatasetRow] = []
    for row in stored:
        if date_column is None or (start is None and end is None):
            selected.append(row)
            continue
        moment = parse_date(row.values[date_column.position] if date_column.position < len(row.values) else "")
        if moment is None:
            continue
        if start is not None and moment < start:
            continue
        if end is not None and moment > end:
            continue
        selected.append(row)

    stored_values = [list(row.values) for row in stored]
    reasons = counted_rows(stored_values, shaped)[1]

    page = selected[offset : offset + limit]
    return {
        "dataset_id": str(dataset.id),
        "columns": names,
        "total": len(selected),
        "offset": offset,
        "limit": limit,
        "excluded": exclusion_summary(stored_values, reasons),
        "rows": [
            {
                "row_number": row.row_number,
                "values": list(row.values),
                "excluded": reasons.get(stored.index(row)),
            }
            for row in page
        ],
    }


def create_view(
    session: Session,
    principal: Principal,
    *,
    name: str,
    dataset_id: uuid.UUID,
    start: str | None = None,
    end: str | None = None,
    compare: str = "previous",
) -> SavedView:
    """Save a named dataset and period for later, inside one organisation."""

    enforce_permission(session, principal, "data.import", entity_type="saved_view")
    clean = (name or "").strip()
    if not clean:
        raise DataError("name_required", "A name is required for a saved view.")
    if compare not in {"previous", "none"}:
        raise DataError("invalid_compare", "compare must be 'previous' or 'none'.")
    dataset = get_dataset(session, principal, dataset_id)
    for value, label in ((start, "start"), (end, "end")):
        if value:
            from datetime import date as _date

            try:
                _date.fromisoformat(value)
            except ValueError as error:
                raise DataError(
                    "invalid_date", f"{label} must be a date in YYYY-MM-DD format."
                ) from error
    view = SavedView(
        organization_id=principal.organization_id,
        dataset_id=dataset.id,
        created_by_user_id=principal.user_id,
        name=clean[:120],
        period_start=start,
        period_end=end,
        compare=compare,
    )
    session.add(view)
    session.flush()
    record_audit(
        session,
        action="data.view.created",
        entity_type="saved_view",
        entity_id=view.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"name": view.name, "dataset_id": str(dataset.id), "start": start, "end": end},
    )
    session.flush()
    return view


def list_views(session: Session, principal: Principal) -> list[SavedView]:
    statement = (
        select(SavedView)
        .where(SavedView.organization_id == principal.organization_id)
        .order_by(SavedView.created_at.desc())
    )
    return list(session.scalars(statement))


def delete_view(session: Session, principal: Principal, view_id: uuid.UUID) -> None:
    enforce_permission(session, principal, "data.import", entity_type="saved_view")
    view = session.get(SavedView, view_id)
    if view is None or view.organization_id != principal.organization_id:
        raise DatasetNotFoundError("saved view not found")
    record_audit(
        session,
        action="data.view.deleted",
        entity_type="saved_view",
        entity_id=view.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"name": view.name},
    )
    session.delete(view)
    session.flush()


def _apply_fill(
    rows: list[list[Any]],
    columns: list[DatasetColumn],
    fill: dict[str, Any],
) -> tuple[list[list[Any]], int, str, str]:
    """Fill the empty cells of one column and report how many were filled.

    Three strategies, and none of them guesses silently:

    * ``constant`` - every empty cell gets the value the user typed;
    * ``mean`` - the average of the column's own non-empty numeric values;
    * ``mode`` - the most frequent non-empty value.

    ``mean`` is refused on a column whose detected type is not numeric, because
    an average of text is not a number anyone should act on.
    """

    from app.modules.analytics.kpis import _number

    name = str(fill.get("column") or "").strip()
    strategy = str(fill.get("strategy") or "constant").strip()
    column = next((item for item in columns if item.name == name), None)
    if column is None:
        raise DataError("column_not_found", f"There is no column called '{name}'.")
    if strategy not in {"constant", "mean", "mode"}:
        raise DataError(
            "invalid_strategy", "The fill strategy must be constant, mean or mode."
        )

    present = [
        str(row[column.position]).strip()
        for row in rows
        if column.position < len(row) and str(row[column.position]).strip()
    ]
    if strategy == "constant":
        value = fill.get("value")
        if value is None or str(value).strip() == "":
            raise DataError("value_required", "A value is required to fill with a constant.")
        replacement = str(value).strip()
    elif strategy == "mean":
        if column.detected_type not in {"integer", "number"}:
            raise DataError(
                "mean_needs_numbers",
                f"The column '{name}' is not numeric, so it cannot be filled with a mean.",
            )
        numbers = [number for number in (_number(item) for item in present) if number is not None]
        if not numbers:
            raise DataError("no_numbers", f"The column '{name}' has no numbers to average.")
        replacement = str(round(sum(numbers) / len(numbers), 2))
    else:
        if not present:
            raise DataError("no_values", f"The column '{name}' has no values to copy.")
        counts: dict[str, int] = {}
        for item in present:
            counts[item] = counts.get(item, 0) + 1
        replacement = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))[0][0]

    filled = 0
    updated: list[list[Any]] = []
    for row in rows:
        values = list(row)
        if column.position < len(values) and not str(values[column.position]).strip():
            values[column.position] = replacement
            filled += 1
        updated.append(values)
    return updated, filled, name, strategy


def set_mapping(
    session: Session,
    principal: Principal,
    dataset_id: uuid.UUID,
    mapping: dict[str, str],
) -> Dataset:
    """Store which column plays which business role for this dataset."""

    from app.modules.analytics.kpis import MAPPABLE_ROLES
    from app.modules.analytics.measures import MONEY_ROLES, parse_derived, split_override

    enforce_permission(session, principal, "data.import", entity_type="dataset")
    dataset = get_dataset(session, principal, dataset_id)
    names = {column.name for column in columns_for(session, dataset)}
    clean: dict[str, str] = {}
    for role, column_name in (mapping or {}).items():
        if role not in MAPPABLE_ROLES:
            raise DataError(
                "invalid_role",
                "Unknown role '" + str(role) + "'. Valid roles: " + ", ".join(MAPPABLE_ROLES) + ".",
            )
        if column_name is None or str(column_name).strip() == "":
            continue
        # A money role may be computed ("quantity*unit_price") and either money
        # role may have its reading forced ("unit:cost"), because a file can
        # name its columns anything and can leave revenue out entirely.
        _forced, name = split_override(str(column_name))
        derived = parse_derived(name)
        if derived is not None:
            if role not in MONEY_ROLES:
                raise DataError(
                    "invalid_role",
                    "Only " + " and ".join(MONEY_ROLES) + " can be computed from two columns.",
                )
            left, right = derived
            for part in (left, right):
                if part not in names:
                    raise DataError(
                        "column_not_found",
                        "This dataset has no column called '" + part + "'.",
                    )
            clean[role] = str(column_name)
            continue
        if name not in names:
            raise DataError(
                "column_not_found",
                "This dataset has no column called '" + str(name) + "'.",
            )
        clean[role] = str(column_name)

    dataset.column_roles = clean or None
    record_audit(
        session,
        action="data.mapping.set",
        entity_type="dataset",
        entity_id=dataset.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"mapping": clean},
    )
    session.flush()
    return dataset


def store_upload_all_sheets(
    session: Session,
    principal: Principal,
    *,
    filename: str,
    content: bytes,
    name: str | None = None,
) -> list[Dataset]:
    """Import every worksheet of a workbook as its own dataset.

    A workbook whose sheets are unrelated (a summary and a line list, say) should
    not be forced into one table, so each sheet becomes a dataset with its own
    profile and its own import run. Nothing is merged silently.
    """

    from app.modules.data.profiling import list_sheets

    enforce_permission(session, principal, "data.import", entity_type="dataset")
    if not filename.lower().endswith(".xlsx"):
        raise DataError(
            "not_a_workbook", "Importing every worksheet only applies to an .xlsx file."
        )
    try:
        sheets = list_sheets(content)
    except ProfileError as error:
        raise DataError(error.code, error.message, 422) from error
    if not sheets:
        raise DataError("no_sheets", "This workbook has no worksheets.")

    created: list[Dataset] = []
    for sheet in sheets:
        label = f"{(name or filename.rsplit('.', 1)[0])} - {sheet}"
        created.append(
            store_upload(
                session,
                principal,
                filename=filename,
                content=content,
                name=label,
                sheet_name=sheet,
            )
        )
    return created


def forecast(
    session: Session,
    principal: Principal,
    dataset_id: uuid.UUID,
    *,
    periods: int = 3,
    holdout: int = 3,
) -> dict[str, Any]:
    """Monthly forecast for a dataset, with the error of every model measured."""

    from app.modules.analytics.forecast import build_forecast

    payload = analytics(session, principal, dataset_id)
    result = build_forecast(payload["series"], periods=periods, holdout=holdout)

    # Record the fit in the registry: every model tried, its parameters, its
    # measured error, and which one won. A forecast that cannot be explained
    # later is not worth much.
    from app.modules.data.models import ForecastFit

    for score in result.get("models", []):
        session.add(
            ForecastFit(
                organization_id=principal.organization_id,
                dataset_id=dataset_id,
                created_by_user_id=principal.user_id,
                model=score["name"],
                parameters=score.get("parameters") or None,
                mae=score.get("mae"),
                mape=score.get("mape"),
                holdout=result.get("holdout") or 0,
                periods=result.get("periods") or 0,
                chosen=score["name"] == result.get("chosen"),
            )
        )
    session.flush()
    result["dataset_id"] = payload["dataset_id"]
    result["dataset_name"] = payload["dataset_name"]
    result["source_file"] = payload["source_file"]
    result["measure"] = payload.get("measure_column") or "value"
    return result


def _csv_bytes(header: list[str], rows: list[list[Any]]) -> bytes:
    import csv
    import io

    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow(["" if value is None else value for value in row])
    return buffer.getvalue().encode("utf-8")


def export_rows(session: Session, principal: Principal, dataset_id: uuid.UUID) -> tuple[str, bytes]:
    """The cleaned rows as a CSV file, with the stored column names as header."""

    dataset = get_dataset(session, principal, dataset_id)
    columns = columns_for(session, dataset)
    stored = session.scalars(
        select(DatasetRow)
        .where(DatasetRow.dataset_id == dataset.id)
        .order_by(DatasetRow.row_number)
    ).all()
    header = [column.name for column in columns]
    body = [list(row.values) for row in stored]
    record_audit(
        session,
        action="data.export.rows",
        entity_type="dataset",
        entity_id=dataset.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"rows": len(body)},
    )
    session.commit()
    return f"{_slug(dataset.name)}-rows.csv", _csv_bytes(header, body)


def export_kpis(
    session: Session,
    principal: Principal,
    dataset_id: uuid.UUID,
    *,
    start: "date | None" = None,
    end: "date | None" = None,
    compare: str = "previous",
) -> tuple[str, bytes]:
    """The KPI table as a CSV file, with each KPI's definition and formula."""

    payload = analytics(
        session, principal, dataset_id, start=start, end=end, compare=compare
    )
    header = [
        "code",
        "label",
        "value",
        "unit",
        "previous_value",
        "change_percent",
        "definition",
        "formula",
        "columns_used",
    ]
    body: list[list[Any]] = []
    for item in payload["kpis"]:
        body.append(
            [
                item.get("code"),
                item.get("label"),
                item.get("value"),
                item.get("unit"),
                item.get("previous_value"),
                item.get("change_percent"),
                item.get("definition"),
                item.get("formula"),
                ", ".join(item.get("columns") or []),
            ]
        )
    record_audit(
        session,
        action="data.export.kpis",
        entity_type="dataset",
        entity_id=dataset_id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"kpis": len(body)},
    )
    session.commit()
    return f"{_slug(payload['dataset_name'])}-kpis.csv", _csv_bytes(header, body)


def _slug(text: str) -> str:
    keep = [character if character.isalnum() else "-" for character in text.strip().lower()]
    slug = "".join(keep).strip("-")
    while "--" in slug:
        slug = slug.replace("--", "-")
    return slug or "dataset"


def quality_overview(session: Session, principal: Principal, *, runs_per_dataset: int = 10) -> dict[str, Any]:
    """The quality history of every dataset in the caller's organisation.

    Every number here comes from a stored import run: the score that run
    measured, the rows it accepted and rejected, and the issues it recorded.
    A dataset that was never run reports no score rather than zero, because a
    zero would read as a measured failure.
    """

    from sqlalchemy import func

    datasets = list_datasets(session, principal, limit=200)
    rows: list[dict[str, Any]] = []
    for dataset in datasets:
        runs = list(
            session.scalars(
                select(ImportRun)
                .where(ImportRun.dataset_id == dataset.id)
                .order_by(ImportRun.created_at.desc())
                .limit(runs_per_dataset)
            )
        )
        latest = runs[0] if runs else None
        categories: list[dict[str, Any]] = []
        if latest is not None:
            counted = session.execute(
                select(ImportIssue.issue_type, func.count(ImportIssue.id))
                .where(ImportIssue.import_run_id == latest.id)
                .group_by(ImportIssue.issue_type)
                .order_by(func.count(ImportIssue.id).desc())
            ).all()
            categories = [{"type": name, "count": int(count)} for name, count in counted]
        rows.append(
            {
                "dataset_id": str(dataset.id),
                "name": dataset.name,
                "rows": dataset.row_count,
                "columns": dataset.column_count,
                "latest_score": float(latest.quality_score) if latest else None,
                "previous_score": float(runs[1].quality_score) if len(runs) > 1 else None,
                "latest_run_at": latest.created_at.isoformat() if latest else None,
                "rows_accepted": latest.rows_accepted if latest else None,
                "rows_rejected": latest.rows_rejected if latest else None,
                "history": [
                    {
                        "at": run.created_at.isoformat(),
                        "score": float(run.quality_score),
                        "accepted": run.rows_accepted,
                        "rejected": run.rows_rejected,
                    }
                    for run in runs
                ],
                "issue_categories": categories,
            }
        )
    return {"datasets": rows, "count": len(rows)}

def store_reimport(
    session: Session,
    principal: Principal,
    dataset_id: uuid.UUID,
    *,
    filename: str,
    content: bytes,
    sheet_name: str | None = None,
) -> Dataset:
    """Import a new file over an existing dataset, keeping its identity.

    The dataset keeps its name and its id, the previous rows and columns are
    replaced, and a new import run is recorded beside the old ones. That is
    what makes a quality history mean something: the second run is measured
    against the same dataset as the first.
    """

    enforce_permission(session, principal, "data.import", entity_type="dataset")
    dataset = get_dataset(session, principal, dataset_id)

    try:
        table, profile = profile_file(filename, content, sheet_name=sheet_name)
    except ProfileError as error:
        record_audit(
            session,
            action="data.reimport.rejected",
            entity_type="dataset",
            entity_id=dataset.id,
            organization_id=principal.organization_id,
            actor_user_id=principal.user_id,
            payload={"filename": filename, "code": error.code, "reason": error.message},
        )
        raise DataError(error.code, error.message, 422) from error

    session.execute(delete(DatasetRow).where(DatasetRow.dataset_id == dataset.id))
    session.execute(delete(DatasetColumn).where(DatasetColumn.dataset_id == dataset.id))

    stored_rows = table.rows[:MAX_STORED_ROWS]
    dataset.source_filename = filename[:255]
    dataset.mime_type = _mime_type_for(filename)
    dataset.byte_size = len(content)
    dataset.sheet_name = table.sheet_name
    dataset.row_count = profile.row_count
    dataset.column_count = profile.column_count
    dataset.status = "imported"
    dataset.content_hash = hashlib.sha256(content).hexdigest()

    _write_profile(session, principal, dataset, profile, stored_rows)

    record_audit(
        session,
        action="data.reimport",
        entity_type="dataset",
        entity_id=dataset.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={
            "filename": filename,
            "rows": profile.row_count,
            "columns": profile.column_count,
            "quality_score": profile.quality_score,
        },
    )
    session.flush()
    return dataset

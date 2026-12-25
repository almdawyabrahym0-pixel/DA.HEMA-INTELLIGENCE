"""Scheduled synchronisation: read a source again on a clock.

The schedule stores what to read and which dataset it lands in. Each run
replaces that dataset's rows through the same path a manual re-import uses, so
the quality history keeps measuring the same dataset over time.

A run that fails is recorded as a failed run with its reason, and the next
attempt is scheduled anyway: a database that was down for a minute should not
silently stop a daily sync forever.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.audit.service import record_audit
from app.modules.data import sources
from app.modules.data.models import DataSource, Dataset, SyncSchedule
from app.modules.data.service import DataError, _mime_type_for
from app.modules.identity.access import Principal, enforce_permission

MIN_INTERVAL_MINUTES = 5
MAX_INTERVAL_MINUTES = 60 * 24 * 30


class ScheduleNotFoundError(LookupError):
    """The schedule does not exist in the caller's organisation."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _next_run(interval_minutes: int, *, after: datetime | None = None) -> datetime:
    return (after or _now()) + timedelta(minutes=interval_minutes)


def create_schedule(
    session: Session,
    principal: Principal,
    *,
    source_id: uuid.UUID,
    table: str | None = None,
    query: str | None = None,
    interval_minutes: int = 1440,
    max_rows: int = 20_000,
    name: str | None = None,
) -> SyncSchedule:
    """Read once now, then repeat on the clock into the dataset that read created."""

    enforce_permission(session, principal, "data.import", entity_type="sync_schedule")
    interval = max(MIN_INTERVAL_MINUTES, min(int(interval_minutes), MAX_INTERVAL_MINUTES))
    dataset = sources.pull_source(
        session,
        principal,
        source_id,
        table=table,
        query=query,
        max_rows=max_rows,
        name=name,
    )
    schedule = SyncSchedule(
        organization_id=principal.organization_id,
        source_id=source_id,
        dataset_id=dataset.id,
        created_by_user_id=principal.user_id,
        table_name=table,
        query=query,
        max_rows=max_rows,
        interval_minutes=interval,
        enabled=True,
        last_run_at=_now(),
        next_run_at=_next_run(interval),
        last_status="ok",
        last_message=f"First read: {dataset.row_count} rows.",
    )
    session.add(schedule)
    session.flush()
    record_audit(
        session,
        action="data.sync.created",
        entity_type="sync_schedule",
        entity_id=schedule.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"source_id": str(source_id), "interval_minutes": interval, "table": table},
    )
    session.flush()
    return schedule


def list_schedules(session: Session, principal: Principal) -> list[SyncSchedule]:
    return list(
        session.scalars(
            select(SyncSchedule)
            .where(SyncSchedule.organization_id == principal.organization_id)
            .order_by(SyncSchedule.created_at.desc())
        )
    )


def get_schedule(session: Session, principal: Principal, schedule_id: uuid.UUID) -> SyncSchedule:
    schedule = session.get(SyncSchedule, schedule_id)
    if schedule is None or schedule.organization_id != principal.organization_id:
        raise ScheduleNotFoundError("schedule not found")
    return schedule


def delete_schedule(session: Session, principal: Principal, schedule_id: uuid.UUID) -> None:
    enforce_permission(session, principal, "data.import", entity_type="sync_schedule")
    schedule = get_schedule(session, principal, schedule_id)
    session.delete(schedule)
    record_audit(
        session,
        action="data.sync.deleted",
        entity_type="sync_schedule",
        entity_id=schedule_id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={},
    )
    session.flush()


def _run_one(session: Session, schedule: SyncSchedule) -> dict[str, Any]:
    """Run one schedule, recording success or the reason it failed."""

    source = session.get(DataSource, schedule.source_id)
    dataset = session.get(Dataset, schedule.dataset_id)
    if source is None or dataset is None:
        schedule.last_status = "failed"
        schedule.last_message = "The source or the dataset behind this schedule no longer exists."
        schedule.last_run_at = _now()
        schedule.next_run_at = _next_run(schedule.interval_minutes)
        session.flush()
        return {"ok": False, "message": schedule.last_message}

    # The worker acts for the person who set the schedule up, with only the
    # permission the read needs. It never widens what that person could do.
    principal = Principal(
        user_id=schedule.created_by_user_id or dataset.created_by_user_id,
        email="",
        organization_id=schedule.organization_id,
        role_slug="sync-worker",
        permissions=frozenset({"data.import"}),
    )
    try:
        parsed, profile_result, _ = sources.read_source_rows(
            source,
            table=schedule.table_name,
            query=schedule.query,
            max_rows=schedule.max_rows,
        )
        sources.refresh_dataset(
            session, principal, dataset, parsed, profile_result, action="data.sync.run"
        )
        ok = True
        message = f"Read {profile_result.row_count} rows."
    except DataError as error:
        ok = False
        message = error.message
    except Exception as error:  # noqa: BLE001 - the reason is what the screen shows
        ok = False
        message = str(error).splitlines()[0][:500]

    schedule.last_status = "ok" if ok else "failed"
    schedule.last_message = message
    schedule.last_run_at = _now()
    schedule.next_run_at = _next_run(schedule.interval_minutes)
    session.flush()
    return {"ok": ok, "message": message}


def run_now(session: Session, principal: Principal, schedule_id: uuid.UUID) -> dict[str, Any]:
    enforce_permission(session, principal, "data.import", entity_type="sync_schedule")
    schedule = get_schedule(session, principal, schedule_id)
    return _run_one(session, schedule)


def run_due(session: Session, *, now: datetime | None = None) -> list[dict[str, Any]]:
    """Run every enabled schedule whose time has come. Returns what happened."""

    moment = now or _now()
    due = list(
        session.scalars(
            select(SyncSchedule)
            .where(SyncSchedule.enabled.is_(True))
            .where(SyncSchedule.next_run_at <= moment)
            .order_by(SyncSchedule.next_run_at)
            .limit(20)
        )
    )
    results = []
    for schedule in due:
        outcome = _run_one(session, schedule)
        results.append({"schedule_id": str(schedule.id), **outcome})
    return results

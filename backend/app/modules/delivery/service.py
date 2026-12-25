"""Scheduling a report and running what is due.

A run renders the stored report to its PDF, sends it through whichever
transport this installation has, and records the outcome either way. When no
transport is configured the schedule still runs and still records, with the
status saying so: a person can then send the file by hand rather than
wondering whether the schedule fired.

The next run is computed from the moment the run happened, not from the moment
it was due, so a worker that was stopped for a day does not fire twenty-four
times to catch up.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.audit.service import record_audit
from app.modules.delivery.models import (
    FAILED,
    NOT_CONFIGURED,
    SENT,
    ReportDelivery,
    ReportSchedule,
)
from app.modules.identity.access import Principal, enforce_permission
from app.modules.notifications import email as transport
from app.modules.reports.service import _build_message
from app.modules.data.models import Report


class ScheduleNotFoundError(LookupError):
    """No such schedule in the caller's organisation."""


class ScheduleError(ValueError):
    """The schedule cannot be made as asked."""


def create(
    session: Session,
    principal: Principal,
    *,
    report_id: uuid.UUID,
    name: str,
    recipients: list[str],
    interval_hours: int = 24,
) -> ReportSchedule:
    enforce_permission(session, principal, "analytics.read", entity_type="report_schedule")
    report = session.get(Report, report_id)
    if report is None or report.organization_id != principal.organization_id:
        raise ScheduleError("No report with that id in this organisation.")
    cleaned = [address.strip() for address in recipients if "@" in address]
    if not cleaned:
        raise ScheduleError("A schedule needs at least one valid email address.")
    if interval_hours < 1 or interval_hours > 24 * 30:
        raise ScheduleError("The interval must be between 1 hour and 30 days.")
    schedule = ReportSchedule(
        organization_id=principal.organization_id,
        report_id=report.id,
        name=name.strip()[:160] or report.name,
        recipients=cleaned,
        interval_hours=interval_hours,
        next_run_at=datetime.now(timezone.utc) + timedelta(hours=interval_hours),
        created_by_user_id=principal.user_id,
    )
    session.add(schedule)
    session.flush()
    record_audit(
        session,
        action="report_schedule.created",
        entity_type="report_schedule",
        entity_id=schedule.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"report_id": str(report.id), "recipients": len(cleaned), "interval_hours": interval_hours},
    )
    session.commit()
    return schedule


def list_schedules(session: Session, principal: Principal) -> list[ReportSchedule]:
    enforce_permission(session, principal, "analytics.read", entity_type="report_schedule")
    statement = (
        select(ReportSchedule)
        .where(ReportSchedule.organization_id == principal.organization_id)
        .order_by(ReportSchedule.created_at.desc())
    )
    return list(session.scalars(statement))


def get_schedule(session: Session, principal: Principal, schedule_id: uuid.UUID) -> ReportSchedule:
    schedule = session.get(ReportSchedule, schedule_id)
    if schedule is None or schedule.organization_id != principal.organization_id:
        raise ScheduleNotFoundError("schedule not found")
    return schedule


def delete_schedule(session: Session, principal: Principal, schedule_id: uuid.UUID) -> None:
    enforce_permission(session, principal, "analytics.read", entity_type="report_schedule")
    schedule = get_schedule(session, principal, schedule_id)
    record_audit(
        session,
        action="report_schedule.deleted",
        entity_type="report_schedule",
        entity_id=schedule.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"name": schedule.name},
    )
    session.delete(schedule)
    session.commit()


def deliveries(session: Session, principal: Principal, schedule_id: uuid.UUID) -> list[ReportDelivery]:
    get_schedule(session, principal, schedule_id)
    statement = (
        select(ReportDelivery)
        .where(ReportDelivery.schedule_id == schedule_id)
        .order_by(ReportDelivery.ran_at.desc())
        .limit(100)
    )
    return list(session.scalars(statement))


def run_schedule(session: Session, schedule: ReportSchedule, *, now: datetime | None = None) -> ReportDelivery:
    """Send one schedule's report and record what happened."""
    moment = now or datetime.now(timezone.utc)
    report = session.get(Report, schedule.report_id)
    status = SENT
    transport_name: str | None = None
    error: str | None = None
    if report is None:
        status, error = FAILED, "The report this schedule points at no longer exists."
    elif not transport.configured():
        status, error = NOT_CONFIGURED, transport.not_configured_message()
    else:
        settings = get_settings()
        sender = settings.resend_from if settings.email_provider == "resend" else settings.smtp_from
        for recipient in schedule.recipients:
            message = _build_message(report, sender=sender, recipient=recipient)
            try:
                delivery = transport.send(message)
            except (transport.MailNotConfigured, transport.MailSendFailed) as failure:
                status, error = FAILED, str(failure)
                break
            transport_name = delivery.provider
    record = ReportDelivery(
        schedule_id=schedule.id,
        recipients=list(schedule.recipients),
        status=status,
        transport=transport_name,
        error=error,
        ran_at=moment,
        detail={"report": report.name if report is not None else None},
    )
    session.add(record)
    schedule.last_run_at = moment
    schedule.last_status = status
    schedule.next_run_at = moment + timedelta(hours=schedule.interval_hours)
    session.flush()
    return record


def run_due(session: Session, *, now: datetime | None = None) -> list[dict[str, Any]]:
    """Run every active schedule whose time has come."""
    moment = now or datetime.now(timezone.utc)
    statement = select(ReportSchedule).where(
        ReportSchedule.is_active.is_(True), ReportSchedule.next_run_at <= moment
    )
    results: list[dict[str, Any]] = []
    for schedule in session.scalars(statement):
        record = run_schedule(session, schedule, now=moment)
        results.append(
            {
                "schedule_id": str(schedule.id),
                "name": schedule.name,
                "status": record.status,
                "recipients": len(record.recipients),
            }
        )
    session.commit()
    return results


def as_dict(schedule: ReportSchedule) -> dict[str, Any]:
    return {
        "id": str(schedule.id),
        "report_id": str(schedule.report_id),
        "name": schedule.name,
        "recipients": list(schedule.recipients or []),
        "interval_hours": schedule.interval_hours,
        "is_active": schedule.is_active,
        "next_run_at": schedule.next_run_at.isoformat() if schedule.next_run_at else None,
        "last_run_at": schedule.last_run_at.isoformat() if schedule.last_run_at else None,
        "last_status": schedule.last_status,
        "created_at": schedule.created_at.isoformat(),
    }


def delivery_as_dict(record: ReportDelivery) -> dict[str, Any]:
    return {
        "id": str(record.id),
        "recipients": list(record.recipients or []),
        "status": record.status,
        "transport": record.transport,
        "error": record.error,
        "ran_at": record.ran_at.isoformat(),
    }

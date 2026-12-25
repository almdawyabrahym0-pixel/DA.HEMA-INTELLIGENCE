"""Sweep the KPIs and raise what is at warning or critical.

A sweep reads each KPI's current measurement through the same code the
analytics page uses, so an alert can never disagree with the number on screen.
An alert that is already open for the same KPI at the same level is not raised
again: the list stays a list of problems, not of sweeps.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.alerts.models import ACKNOWLEDGED, OPEN, AlertEvent
from app.modules.analytics import kpi as kpi_service
from app.modules.audit.service import record_audit
from app.modules.identity.access import Principal, enforce_permission
from app.modules.notifications.models import NOT_CONFIGURED, QUEUED, SENT, Notification
from app.modules.notifications.service import approvers
from app.modules.notifications import email as transport

LEVELS = ("warning", "critical")
ALERT_KIND = "kpi_alert"


class AlertNotFoundError(LookupError):
    """No such alert in the caller's organisation."""


def _open_event(session: Session, principal: Principal, kpi_id, level: str) -> AlertEvent | None:
    statement = select(AlertEvent).where(
        AlertEvent.organization_id == principal.organization_id,
        AlertEvent.kpi_id == kpi_id,
        AlertEvent.level == level,
        AlertEvent.state == OPEN,
    )
    return session.scalars(statement).first()


def _notify(session: Session, principal: Principal, event: AlertEvent) -> int:
    """Tell the people who can approve decisions; that is who acts on a KPI."""
    sent = 0
    can_send = transport.configured()
    for user in approvers(session, principal.organization_id):
        notification = Notification(
            organization_id=principal.organization_id,
            user_id=user.id,
            email=user.email,
            kind=ALERT_KIND,
            subject=("KPI " + event.level + ": " + event.kpi_name)[:200],
            body=event.message,
            status=QUEUED,
        )
        session.add(notification)
        session.flush()
        if not can_send or not notification.email:
            notification.status = NOT_CONFIGURED
            notification.error = transport.not_configured_message()
            continue
        from email.message import EmailMessage

        message = EmailMessage()
        message["From"] = "no-reply@localhost"
        message["To"] = notification.email
        message["Subject"] = notification.subject
        message.set_content(notification.body)
        try:
            delivery = transport.send(message)
        except (transport.MailNotConfigured, transport.MailSendFailed) as error:
            notification.status = "failed"
            notification.error = str(error)
            continue
        notification.status = SENT
        notification.transport = delivery.provider
        notification.sent_at = datetime.now(timezone.utc)
        sent += 1
    return sent


def sweep(session: Session, principal: Principal) -> dict[str, Any]:
    """Measure every KPI and raise one alert per open breach."""
    enforce_permission(session, principal, "analytics.read", entity_type="alert")
    return _sweep(session, principal)


def sweep_organization(session: Session, organization_id: uuid.UUID) -> dict[str, Any]:
    """The same sweep, for the worker: no person is acting, so no permission is checked.

    The worker only ever runs this for organisations that exist and only reads
    their own KPIs; it is the same code path as the page, with the permission
    check done once at the door rather than per row.
    """
    system = Principal(
        user_id=uuid.UUID(int=0),
        email="worker@dahema.local",
        organization_id=organization_id,
        role_slug="system",
        permissions=frozenset({"analytics.read", "decision.read"}),
    )
    return _sweep(session, system)


def _sweep(session: Session, principal: Principal) -> dict[str, Any]:
    raised: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []
    checked = 0
    for definition in kpi_service.list_kpis(session, principal):
        checked += 1
        measurement = kpi_service.evaluate(session, principal, definition)
        level = measurement["status"]
        if level not in LEVELS:
            continue
        if _open_event(session, principal, definition.id, level):
            skipped.append({"kpi": measurement["name"], "level": level, "reason": "already open"})
            continue
        value = measurement["value"]
        message = (
            "%s is %s: measured %s against a target of %s."
            % (measurement["name"], level, value, measurement["target"])
        )
        event = AlertEvent(
            organization_id=principal.organization_id,
            kpi_id=definition.id,
            kpi_name=measurement["name"][:200],
            level=level,
            observed_value=value,
            target=measurement["target"],
            message=message,
            state=OPEN,
        )
        session.add(event)
        session.flush()
        notified = _notify(session, principal, event)
        raised.append(
            {
                "id": str(event.id),
                "kpi": event.kpi_name,
                "level": level,
                "observed_value": value,
                "target": event.target,
                "notified": notified,
            }
        )
    record_audit(
        session,
        action="alert.swept",
        entity_type="alert",
        entity_id=str(principal.organization_id),
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"checked": checked, "raised": len(raised), "skipped": len(skipped)},
    )
    session.commit()
    return {"checked": checked, "raised": raised, "skipped": skipped}


def list_events(
    session: Session,
    principal: Principal,
    *,
    state: str | None = None,
    limit: int = 50,
    cursor: "tuple | None" = None,
) -> list[AlertEvent]:
    """The newest alerts first, one page at a time.

    The cursor names the last row of the previous page, so an alert raised
    while somebody is paging does not shift the window (QA-007).
    """

    from sqlalchemy import and_, or_

    statement = (
        select(AlertEvent)
        .where(AlertEvent.organization_id == principal.organization_id)
        .order_by(AlertEvent.created_at.desc(), AlertEvent.id.desc())
        .limit(limit)
    )
    if state:
        statement = statement.where(AlertEvent.state == state)
    if cursor is not None:
        moment, row_id = cursor
        statement = statement.where(
            or_(
                AlertEvent.created_at < moment,
                and_(AlertEvent.created_at == moment, AlertEvent.id < row_id),
            )
        )
    return list(session.scalars(statement))


def acknowledge(
    session: Session, principal: Principal, alert_id: uuid.UUID
) -> AlertEvent:
    enforce_permission(session, principal, "analytics.read", entity_type="alert")
    event = session.get(AlertEvent, alert_id)
    if event is None or event.organization_id != principal.organization_id:
        raise AlertNotFoundError("alert not found")
    if event.state != ACKNOWLEDGED:
        event.state = ACKNOWLEDGED
        event.acknowledged_by_user_id = principal.user_id
        event.acknowledged_at = datetime.now(timezone.utc)
        record_audit(
            session,
            action="alert.acknowledged",
            entity_type="alert",
            entity_id=event.id,
            organization_id=principal.organization_id,
            actor_user_id=principal.user_id,
            payload={"kpi": event.kpi_name, "level": event.level},
        )
        session.commit()
    return event


def as_dict(event: AlertEvent) -> dict[str, Any]:
    return {
        "id": str(event.id),
        "kpi_id": str(event.kpi_id) if event.kpi_id else None,
        "kpi_name": event.kpi_name,
        "level": event.level,
        "observed_value": event.observed_value,
        "target": event.target,
        "message": event.message,
        "state": event.state,
        "acknowledged_at": event.acknowledged_at.isoformat() if event.acknowledged_at else None,
        "created_at": event.created_at.isoformat(),
    }

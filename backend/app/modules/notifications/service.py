"""Notify the people who can act on a decision, and keep what was said.

Nothing here decides anything. It prepares one message per approver, tries the
transport this host has, and records the result either way: a message that
could not be sent keeps its text so a person can still send it from their own
mail client.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.audit.service import record_audit
from app.modules.identity.access import Principal
from app.modules.identity.models import Membership, Permission, RolePermission, User
from app.modules.notifications import email as transport
from app.modules.notifications.models import (
    FAILED,
    NOT_CONFIGURED,
    QUEUED,
    SENT,
    Notification,
)

DECISION_WAITING = "decision_waiting"


class NotificationNotFoundError(LookupError):
    """No such notification in the caller's organisation."""


def approvers(session: Session, organization_id: uuid.UUID) -> list[User]:
    """Everyone in the organisation whose role lets them approve a decision."""
    statement = (
        select(User)
        .join(Membership, Membership.user_id == User.id)
        .join(RolePermission, RolePermission.role_id == Membership.role_id)
        .join(Permission, Permission.id == RolePermission.permission_id)
        .where(
            Membership.organization_id == organization_id,
            Permission.code == "decision.approve",
        )
        .distinct()
    )
    return list(session.scalars(statement))


def _sender() -> str:
    settings = get_settings()
    return (settings.smtp_from or settings.brevo_from or settings.resend_from or "no-reply@localhost").strip()


def _body_for(decision) -> tuple[str, str]:
    subject = "A decision is waiting for your approval: " + decision.title
    lines = [
        decision.title,
        "",
        decision.summary,
        "",
        "Kind: " + decision.kind,
        "Proposed: " + decision.created_at.strftime("%Y-%m-%d %H:%M"),
        "",
        "Open the decisions page to approve or reject it. Nothing is ordered until a",
        "person with approval rights accepts it.",
    ]
    return subject, "\n".join(lines) + "\n"


def _message(notification: Notification, recipient: str) -> EmailMessage:
    message = EmailMessage()
    message["From"] = _sender()
    message["To"] = recipient
    message["Subject"] = notification.subject
    message.set_content(notification.body)
    return message


def notify_decision_waiting(
    session: Session,
    principal: Principal,
    decision,
    *,
    send: bool = True,
) -> list[Notification]:
    """Create one notification per approver and try to deliver it."""
    subject, body = _body_for(decision)
    created: list[Notification] = []
    can_send = transport.configured()
    for user in approvers(session, principal.organization_id):
        notification = Notification(
            organization_id=principal.organization_id,
            user_id=user.id,
            email=user.email,
            kind=DECISION_WAITING,
            subject=subject[:200],
            body=body,
            decision_id=decision.id,
            status=QUEUED,
        )
        session.add(notification)
        created.append(notification)
    session.flush()
    if send and created:
        for notification in created:
            if not can_send or not notification.email:
                notification.status = NOT_CONFIGURED
                notification.error = transport.not_configured_message()
                continue
            try:
                delivery = transport.send(_message(notification, notification.email))
            except (transport.MailNotConfigured, transport.MailSendFailed) as error:
                notification.status = FAILED
                notification.error = str(error)
                continue
            notification.status = SENT
            notification.transport = delivery.provider
            notification.sent_at = datetime.now(timezone.utc)
    record_audit(
        session,
        action="decision.notified",
        entity_type="decision",
        entity_id=decision.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={
            "recipients": len(created),
            "sent": sum(1 for item in created if item.status == SENT),
        },
    )
    session.commit()
    return created


def list_notifications(
    session: Session, principal: Principal, *, unread_only: bool = False
) -> list[Notification]:
    statement = (
        select(Notification)
        .where(
            Notification.organization_id == principal.organization_id,
            (Notification.user_id == principal.user_id) | (Notification.user_id.is_(None)),
        )
        .order_by(Notification.created_at.desc())
        .limit(100)
    )
    if unread_only:
        statement = statement.where(Notification.read_at.is_(None))
    return list(session.scalars(statement))


def get_notification(
    session: Session, principal: Principal, notification_id: uuid.UUID
) -> Notification:
    notification = session.get(Notification, notification_id)
    if notification is None or notification.organization_id != principal.organization_id:
        raise NotificationNotFoundError("notification not found")
    return notification


def mark_read(session: Session, principal: Principal, notification_id: uuid.UUID) -> Notification:
    notification = get_notification(session, principal, notification_id)
    if notification.read_at is None:
        notification.read_at = datetime.now(timezone.utc)
        session.commit()
    return notification


def to_eml(
    session: Session, principal: Principal, notification_id: uuid.UUID
) -> tuple[str, bytes]:
    """The message as a file, for a person to send from their own mail client."""
    notification = get_notification(session, principal, notification_id)
    recipient = notification.email or "recipient@localhost"
    message = _message(notification, recipient)
    filename = "notification-" + str(notification.id)[:8] + ".eml"
    return filename, message.as_bytes()


def as_dict(notification: Notification) -> dict[str, Any]:
    return {
        "id": str(notification.id),
        "kind": notification.kind,
        "subject": notification.subject,
        "body": notification.body,
        "email": notification.email,
        "status": notification.status,
        "transport": notification.transport,
        "error": notification.error,
        "decision_id": str(notification.decision_id) if notification.decision_id else None,
        "sent_at": notification.sent_at.isoformat() if notification.sent_at else None,
        "read_at": notification.read_at.isoformat() if notification.read_at else None,
        "created_at": notification.created_at.isoformat(),
    }

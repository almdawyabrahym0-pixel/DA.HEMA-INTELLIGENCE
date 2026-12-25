"""Writing and reading the audit trail."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import and_, event, or_, select
from sqlalchemy.orm import Session

from app.modules.audit.models import AuditLog


class ImmutableAuditLogError(RuntimeError):
    """Raised when something tries to change or delete an audit record."""


@event.listens_for(AuditLog, "before_update")
def _block_audit_update(_mapper, _connection, _target) -> None:  # pragma: no cover - guard
    raise ImmutableAuditLogError("audit records are append-only and cannot be updated")


@event.listens_for(AuditLog, "before_delete")
def _block_audit_delete(_mapper, _connection, _target) -> None:  # pragma: no cover - guard
    raise ImmutableAuditLogError("audit records are append-only and cannot be deleted")


def record_audit(
    session: Session,
    *,
    action: str,
    entity_type: str,
    entity_id: str | uuid.UUID | None = None,
    organization_id: uuid.UUID | None = None,
    actor_user_id: uuid.UUID | None = None,
    actor_type: str = "user",
    payload: dict[str, Any] | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> AuditLog:
    """Append one audit record and flush it so its id is available."""
    if not action or not action.strip():
        raise ValueError("action is required for an audit record")
    if not entity_type or not entity_type.strip():
        raise ValueError("entity_type is required for an audit record")

    entry = AuditLog(
        action=action.strip(),
        entity_type=entity_type.strip(),
        entity_id=None if entity_id is None else str(entity_id),
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        actor_type=actor_type,
        payload=payload,
        ip_address=ip_address,
        user_agent=user_agent,
    )
    session.add(entry)
    session.flush()
    return entry


def audit_trail(
    session: Session,
    *,
    organization_id: uuid.UUID,
    limit: int = 100,
    cursor: tuple[datetime, uuid.UUID] | None = None,
) -> list[AuditLog]:
    """Newest-first audit records for one tenant.

    ``cursor`` is the keyset position of the last row of the previous page; it
    keeps paging stable while new records are written.
    """
    statement = select(AuditLog).where(AuditLog.organization_id == organization_id)
    if cursor is not None:
        seen_at, seen_id = cursor
        statement = statement.where(
            or_(
                AuditLog.created_at < seen_at,
                and_(AuditLog.created_at == seen_at, AuditLog.id < seen_id),
            )
        )
    statement = statement.order_by(AuditLog.created_at.desc(), AuditLog.id.desc()).limit(limit)
    return list(session.scalars(statement))

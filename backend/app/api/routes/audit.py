"""Reading the audit trail. Requires the audit.read permission."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_permission
from app.modules.audit.service import audit_trail
from app.modules.identity.access import Principal

router = APIRouter(prefix="/audit", tags=["audit"])


class AuditEntry(BaseModel):
    id: str
    action: str
    entity_type: str
    entity_id: str | None
    actor_user_id: str | None
    created_at: str | None
    payload: dict | None


class AuditListResponse(BaseModel):
    count: int
    entries: list[AuditEntry]


@router.get("", summary="Newest audit records for the caller's organisation")
def list_audit(
    limit: int = Query(default=50, ge=1, le=200),
    principal: Principal = Depends(require_permission("audit.read")),
    session: Session = Depends(get_db),
) -> AuditListResponse:
    entries = audit_trail(session, organization_id=principal.organization_id, limit=limit)
    return AuditListResponse(
        count=len(entries),
        entries=[
            AuditEntry(
                id=str(entry.id),
                action=entry.action,
                entity_type=entry.entity_type,
                entity_id=entry.entity_id,
                actor_user_id=str(entry.actor_user_id) if entry.actor_user_id else None,
                created_at=entry.created_at.isoformat() if entry.created_at else None,
                payload=entry.payload,
            )
            for entry in entries
        ],
    )

"""Reading the audit trail. Requires the audit.read permission."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.pagination import InvalidCursorError, decode_cursor, next_cursor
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
    next_cursor: str | None = None


@router.get("", summary="Newest audit records for the caller's organisation")
def list_audit(
    limit: int = Query(default=50, ge=1, le=200),
    cursor: str | None = Query(default=None, description="next_cursor from the previous page"),
    principal: Principal = Depends(require_permission("audit.read")),
    session: Session = Depends(get_db),
) -> AuditListResponse:
    try:
        position = decode_cursor(cursor) if cursor else None
    except InvalidCursorError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    entries = audit_trail(
        session, organization_id=principal.organization_id, limit=limit, cursor=position
    )
    return AuditListResponse(
        count=len(entries),
        next_cursor=next_cursor(entries, limit),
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

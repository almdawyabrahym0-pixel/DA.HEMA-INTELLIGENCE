"""Notifications: what is waiting for this person, and the message as a file."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_permission
from app.modules.identity.access import Principal
from app.modules.notifications.models import Notification
from app.core.text import content_disposition
from app.modules.notifications.service import (
    NotificationNotFoundError,
    as_dict,
    list_notifications,
    mark_read,
    to_eml,
)

router = APIRouter(prefix="/notifications", tags=["notifications"])


class NotificationBody(BaseModel):
    id: str
    kind: str
    subject: str
    body: str
    email: str | None
    status: str
    transport: str | None
    error: str | None
    decision_id: str | None
    sent_at: str | None
    read_at: str | None
    created_at: str


def _body(notification: Notification) -> NotificationBody:
    return NotificationBody(**as_dict(notification))


@router.get("", summary="Notifications for the caller", response_model=list[NotificationBody])
def list_all(
    unread_only: bool = Query(default=False),
    principal: Principal = Depends(require_permission("decision.read")),
    session: Session = Depends(get_db),
) -> list[NotificationBody]:
    return [_body(item) for item in list_notifications(session, principal, unread_only=unread_only)]


@router.post("/{notification_id}/read", summary="Mark one notification read", response_model=NotificationBody)
def read_one(
    notification_id: uuid.UUID,
    principal: Principal = Depends(require_permission("decision.read")),
    session: Session = Depends(get_db),
) -> NotificationBody:
    try:
        return _body(mark_read(session, principal, notification_id))
    except NotificationNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error


@router.get("/{notification_id}/eml", summary="The message as a file to send by hand")
def download(
    notification_id: uuid.UUID,
    principal: Principal = Depends(require_permission("decision.read")),
    session: Session = Depends(get_db),
) -> Response:
    try:
        filename, payload = to_eml(session, principal, notification_id)
    except NotificationNotFoundError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    return Response(
        content=payload,
        media_type="message/rfc822",
        headers={"Content-Disposition": content_disposition(filename)},
    )

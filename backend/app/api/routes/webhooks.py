"""Webhooks: a receiver registered per organisation, and its delivery record."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, status as http_status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_permission
from app.modules.identity.access import Principal
from app.modules.webhooks.service import (
    EVENTS,
    WebhookError,
    WebhookNotFoundError,
    as_dict,
    delete_hook,
    deliveries,
    delivery_as_dict,
    list_hooks,
    register,
)

router = APIRouter(prefix="/webhooks", tags=["webhooks"])


class WebhookBody(BaseModel):
    id: str
    url: str
    events: list[str]
    is_active: bool
    created_at: str


class DeliveryBody(BaseModel):
    id: str
    event: str
    status_code: int | None
    error: str | None
    delivered_at: str | None
    created_at: str


class RegisterRequest(BaseModel):
    url: str = Field(min_length=8, max_length=500)
    events: list[str] = Field(default_factory=lambda: ["decision.approved"])


class RegisteredBody(BaseModel):
    webhook: WebhookBody
    secret: str
    note: str
    events: list[str]


@router.get("/events", summary="Events a webhook can subscribe to")
def available_events(
    principal: Principal = Depends(require_permission("user.read")),
) -> dict:
    return {"events": list(EVENTS)}


@router.get("", summary="Webhooks in the caller's organisation", response_model=list[WebhookBody])
def list_all(
    principal: Principal = Depends(require_permission("user.read")),
    session: Session = Depends(get_db),
) -> list[WebhookBody]:
    return [WebhookBody(**as_dict(hook)) for hook in list_hooks(session, principal)]


@router.post("", status_code=http_status.HTTP_201_CREATED, summary="Register a receiver", response_model=RegisteredBody)
def register_hook(
    payload: RegisterRequest,
    principal: Principal = Depends(require_permission("user.manage")),
    session: Session = Depends(get_db),
) -> RegisteredBody:
    try:
        hook, secret = register(session, principal, url=payload.url, events=payload.events)
    except WebhookError as error:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    return RegisteredBody(
        webhook=WebhookBody(**as_dict(hook)),
        secret=secret,
        note="Use this secret to check the X-DAHEMA-Signature header on every delivery.",
        events=list(EVENTS),
    )


@router.get("/{hook_id}/deliveries", summary="What was sent and what came back", response_model=list[DeliveryBody])
def list_deliveries(
    hook_id: uuid.UUID,
    principal: Principal = Depends(require_permission("user.read")),
    session: Session = Depends(get_db),
) -> list[DeliveryBody]:
    try:
        return [DeliveryBody(**delivery_as_dict(record)) for record in deliveries(session, principal, hook_id)]
    except WebhookNotFoundError as error:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail=str(error)) from error


@router.delete("/{hook_id}", status_code=http_status.HTTP_204_NO_CONTENT, summary="Remove a receiver")
def remove(
    hook_id: uuid.UUID,
    principal: Principal = Depends(require_permission("user.manage")),
    session: Session = Depends(get_db),
) -> None:
    try:
        delete_hook(session, principal, hook_id)
    except WebhookNotFoundError as error:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail=str(error)) from error

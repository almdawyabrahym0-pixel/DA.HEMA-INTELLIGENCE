"""API keys: made once, shown once, revocable."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status as http_status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import get_db, require_permission
from app.core.ratelimit import shared_check as rate_check, shared_record as rate_record
from app.modules.identity.access import Principal
from app.modules.identity.api_keys import (
    ApiKeyError,
    ApiKeyNotFoundError,
    as_dict,
    create,
    list_keys,
    revoke,
)

router = APIRouter(prefix="/api-keys", tags=["api-keys"])


class KeyBody(BaseModel):
    id: str
    name: str
    prefix: str
    scope: str
    created_at: str
    last_used_at: str | None
    revoked_at: str | None


class CreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    scope: str = Field(default="read", description="read or write")


class CreatedBody(BaseModel):
    key: KeyBody
    secret: str
    note: str


@router.get("", summary="Keys in the caller's organisation, never the secrets", response_model=list[KeyBody])
def list_all(
    principal: Principal = Depends(require_permission("user.read")),
    session: Session = Depends(get_db),
) -> list[KeyBody]:
    return [KeyBody(**as_dict(key)) for key in list_keys(session, principal)]


@router.post("", status_code=http_status.HTTP_201_CREATED, summary="Make a key and show it once", response_model=CreatedBody)
def create_key(
    payload: CreateRequest,
    request: Request,
    principal: Principal = Depends(require_permission("user.manage")),
    session: Session = Depends(get_db),
) -> CreatedBody:
    """A key is a credential, so making them in a loop is counted."""

    rate_check(session, request, "api_key_create")
    rate_record(session, request, "api_key_create")
    try:
        key, secret = create(session, principal, name=payload.name, scope=payload.scope)
    except ApiKeyError as error:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    return CreatedBody(
        key=KeyBody(**as_dict(key)),
        secret=secret,
        note="This is the only time the key is shown. Store it now; it cannot be read again.",
    )


@router.delete("/{key_id}", summary="Revoke a key", response_model=KeyBody)
def revoke_key(
    key_id: uuid.UUID,
    principal: Principal = Depends(require_permission("user.manage")),
    session: Session = Depends(get_db),
) -> KeyBody:
    try:
        return KeyBody(**as_dict(revoke(session, principal, key_id)))
    except ApiKeyNotFoundError as error:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail=str(error)) from error

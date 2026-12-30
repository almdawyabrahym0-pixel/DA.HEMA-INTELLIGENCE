"""Organisation members: who they are, what role they hold, whether they may sign in."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status as http_status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.pagination import (
    InvalidCursorError,
    decode_name_cursor,
    encode_name_cursor,
)
from app.api.deps import get_db, require_permission
from app.core.ratelimit import shared_check as rate_check, shared_record as rate_record
from app.modules.identity.access import Principal
from app.modules.identity.members import (
    MemberError,
    MemberNotFoundError,
    change_role,
    list_members,
    set_status,
)

router = APIRouter(prefix="/members", tags=["members"])


class MemberBody(BaseModel):
    user_id: str
    email: str
    full_name: str
    role_slug: str
    role_name: str
    status: str
    is_active: bool
    last_login_at: str | None
    joined_at: str


class RoleChange(BaseModel):
    role_slug: str = Field(min_length=1, max_length=60)


class RoleResult(BaseModel):
    user_id: str
    role_slug: str
    role_name: str


class StatusResult(BaseModel):
    user_id: str
    status: str


@router.get(
    "",
    summary="Members of the caller's organisation, by name, one page at a time",
    response_model=list[MemberBody],
)
def list_all(
    response: Response,
    limit: int = Query(default=50, ge=1, le=200),
    cursor: str | None = Query(default=None, description="X-Next-Cursor from the previous page"),
    principal: Principal = Depends(require_permission("user.read")),
    session: Session = Depends(get_db),
) -> list[MemberBody]:
    try:
        position = decode_name_cursor(cursor) if cursor else None
    except InvalidCursorError as error:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    members = list_members(session, principal, limit=limit, cursor=position)
    if len(members) >= limit and members:
        response.headers["X-Next-Cursor"] = encode_name_cursor(
            members[-1]["full_name"], uuid.UUID(str(members[-1]["membership_id"]))
        )
    return [MemberBody(**member) for member in members]


@router.patch("/{user_id}/role", summary="Change a member's role", response_model=RoleResult)
def update_role(
    user_id: uuid.UUID,
    payload: RoleChange,
    request: Request,
    principal: Principal = Depends(require_permission("user.manage")),
    session: Session = Depends(get_db),
) -> RoleResult:
    """Changing a role is how one account grows its reach: counted per address."""

    rate_check(session, request, "member_role_change")
    rate_record(session, request, "member_role_change")
    try:
        return RoleResult(**change_role(session, principal, user_id, payload.role_slug))
    except MemberNotFoundError as error:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except MemberError as error:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail=str(error)) from error


@router.post("/{user_id}/suspend", summary="Stop a member signing in", response_model=StatusResult)
def suspend(
    user_id: uuid.UUID,
    principal: Principal = Depends(require_permission("user.manage")),
    session: Session = Depends(get_db),
) -> StatusResult:
    try:
        return StatusResult(**set_status(session, principal, user_id, "suspended"))
    except MemberNotFoundError as error:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except MemberError as error:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail=str(error)) from error


@router.post("/{user_id}/reactivate", summary="Let a member sign in again", response_model=StatusResult)
def reactivate(
    user_id: uuid.UUID,
    principal: Principal = Depends(require_permission("user.manage")),
    session: Session = Depends(get_db),
) -> StatusResult:
    try:
        return StatusResult(**set_status(session, principal, user_id, "active"))
    except MemberNotFoundError as error:
        raise HTTPException(status_code=http_status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    except MemberError as error:
        raise HTTPException(status_code=http_status.HTTP_400_BAD_REQUEST, detail=str(error)) from error

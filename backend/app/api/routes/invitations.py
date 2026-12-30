"""Invitations: create, list, revoke, preview and accept."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    csrf_value_for,
    get_db,
    require_permission,
)
from app.modules.identity.access import Principal
from app.modules.identity.auth import login_user
from app.core.ratelimit import (
    shared_check as rate_check,
    shared_record as rate_record,
    shared_reset as rate_reset,
)
from app.modules.identity.invitations import (
    InvitationError,
    accept,
    create_invitation,
    list_invitations,
    preview,
    revoke_invitation,
)

router = APIRouter(prefix="/invitations", tags=["invitations"])


class CreateRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    role: str = Field(default="viewer", max_length=40)


class InvitationBody(BaseModel):
    id: str
    email: str
    role: str
    expires_at: str
    accepted_at: str | None
    link: str | None = None


class PreviewBody(BaseModel):
    email: str
    organization: str
    role: str
    expires_at: str


class AcceptRequest(BaseModel):
    full_name: str = Field(min_length=1, max_length=160)
    password: str = Field(min_length=10, max_length=256)


class AcceptResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    organization: str
    role: str


def _link(token: str, request: Request | None = None) -> str:
    """An invitation link that a person can actually click.

    The configured public address wins; otherwise the address the request
    arrived on is used, which already honours the proxy headers, so a hosted
    install produces an absolute https link without anyone setting a variable.
    """

    from app.core.config import get_settings

    base = get_settings().public_base_url.strip().rstrip("/")
    if not base and request is not None:
        base = str(request.base_url).rstrip("/")
    return (base + "/invite/" + token) if base else ("/invite/" + token)


def _body(invitation, token: str | None = None, request: Request | None = None) -> InvitationBody:
    return InvitationBody(
        id=str(invitation.id),
        email=invitation.email,
        role=getattr(invitation, "role_slug", "") or "",
        expires_at=invitation.expires_at.isoformat(),
        accepted_at=invitation.accepted_at.isoformat() if invitation.accepted_at else None,
        link=_link(token, request) if token else None,
    )


@router.post("", status_code=status.HTTP_201_CREATED, summary="Invite someone to the organisation")
def create(
    payload: CreateRequest,
    request: Request,
    principal: Principal = Depends(require_permission("user.manage")),
    session: Session = Depends(get_db),
) -> InvitationBody:
    rate_check(session, request, "member_invite")
    rate_record(session, request, "member_invite")
    try:
        invitation, token = create_invitation(
            session, principal, email=payload.email, role_slug=payload.role
        )
    except InvitationError as error:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    body = _body(invitation, token, request)
    body.role = payload.role
    return body


@router.get("", summary="Pending invitations for the caller's organisation")
def list_pending(
    principal: Principal = Depends(require_permission("user.manage")),
    session: Session = Depends(get_db),
) -> list[InvitationBody]:
    from app.modules.identity.models import Role

    bodies = []
    for invitation in list_invitations(session, principal):
        role = session.get(Role, invitation.role_id)
        body = _body(invitation)
        body.role = role.slug if role else ""
        bodies.append(body)
    return bodies


@router.delete("/{invitation_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Revoke an invitation")
def revoke(
    invitation_id: uuid.UUID,
    principal: Principal = Depends(require_permission("user.manage")),
    session: Session = Depends(get_db),
) -> Response:
    try:
        revoke_invitation(session, principal, invitation_id)
    except InvitationError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{token}/preview", summary="What the acceptance page may show (public)")
def preview_invitation(token: str, session: Session = Depends(get_db)) -> PreviewBody:
    try:
        return PreviewBody(**preview(session, token))
    except InvitationError as error:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(error)) from error


@router.post("/{token}/accept", summary="Accept an invitation and sign in (public)")
def accept_invitation(
    token: str,
    payload: AcceptRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_db),
) -> AcceptResponse:
    """The invitation token is the only secret in the link, so guessing it is limited.

    The counter is per address, not per token: a guesser sends a different token
    every time, and counting each one separately would never block them.
    """

    rate_check(session, request, "invitation_accept")
    try:
        user, organization = accept(
            session, token, full_name=payload.full_name, password=payload.password
        )
    except InvitationError as error:
        rate_record(session, request, "invitation_accept")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    rate_reset(session, request, "invitation_accept")

    access_token, principal, _expires = login_user(
        session,
        email=user.email,
        password=payload.password,
        organization_id=organization.id,
        ip_address=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    from app.core.config import get_settings

    settings = get_settings()
    response.set_cookie(
        SESSION_COOKIE,
        access_token,
        httponly=True,
        samesite=settings.cookie_samesite,
        path="/",
        max_age=43200,
        secure=settings.cookie_secure,
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf_value_for(access_token),
        httponly=False,
        samesite=settings.cookie_samesite,
        path="/",
        max_age=43200,
        secure=settings.cookie_secure,
    )
    return AcceptResponse(
        access_token=access_token, organization=organization.name, role=principal.role_slug
    )

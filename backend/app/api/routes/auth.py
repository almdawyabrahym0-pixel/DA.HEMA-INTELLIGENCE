"""Login, logout and identity of the current principal."""

from __future__ import annotations

import secrets
import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.api.deps import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    csrf_value_for,
    bearer_token,
    current_principal,
    get_db,
)
from app.core.ratelimit import login_limiter, login_key
from app.modules.identity.access import Principal
from app.modules.identity.auth import (
    AccountDisabledError,
    InvalidCredentialsError,
    MembershipRequiredError,
    login_user,
    logout,
)

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320, examples=["owner@example.com"])
    password: str = Field(min_length=1, max_length=256, examples=["your password"])
    organization_id: uuid.UUID | None = None


class PrincipalBody(BaseModel):
    user_id: str
    email: str
    organization_id: str
    role: str
    permissions: list[str]


class LoginResponse(BaseModel):
    access_token: str = Field(description="Send this as: Authorization: Bearer <access_token>")
    token_type: str = "bearer"
    expires_at: str
    principal: PrincipalBody


class LogoutResponse(BaseModel):
    revoked: bool


def _principal_body(principal: Principal) -> PrincipalBody:
    return PrincipalBody(**{
        "user_id": str(principal.user_id),
        "email": principal.email,
        "organization_id": str(principal.organization_id),
        "role": principal.role_slug,
        "permissions": sorted(principal.permissions),
    })


@router.post("/login", summary="Exchange credentials for a session token")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_db),
) -> LoginResponse:
    client = request.client
    key = login_key(client.host if client else None, payload.email)
    if login_limiter.blocked(key):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many sign-in attempts. Wait a few minutes and try again.",
            headers={"Retry-After": str(login_limiter.retry_after(key))},
        )
    try:
        token, principal, expires_at = login_user(
            session,
            email=payload.email,
            password=payload.password,
            organization_id=payload.organization_id,
            ip_address=client.host if client else None,
            user_agent=request.headers.get("user-agent"),
        )
    except InvalidCredentialsError as error:
        login_limiter.record_failure(key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail=str(error)
        ) from error
    except (AccountDisabledError, MembershipRequiredError) as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(error)
        ) from error

    login_limiter.reset(key)
    # The session token goes into an httpOnly cookie: the page's own JavaScript
    # can never read it. A separate, readable CSRF cookie is paired with it and
    # must come back in the X-CSRF-Token header on every state-changing request.
    # secure=True is the right setting as soon as the app is served over HTTPS.
    settings = get_settings()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,
        samesite="lax",
        path="/",
        max_age=43200,
        secure=settings.cookie_secure,
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf_value_for(token),
        httponly=False,
        samesite="lax",
        path="/",
        max_age=43200,
        secure=settings.cookie_secure,
    )
    return LoginResponse(
        access_token=token,
        token_type="bearer",
        expires_at=expires_at.isoformat(),
        principal=_principal_body(principal),
    )


@router.post("/logout", summary="Revoke the current session")
def logout_route(
    response: Response,
    token: str = Depends(bearer_token),
    session: Session = Depends(get_db),
) -> LogoutResponse:
    revoked = logout(session, token)
    response.delete_cookie(SESSION_COOKIE, path="/")
    response.delete_cookie(CSRF_COOKIE, path="/")
    return LogoutResponse(revoked=revoked)


@router.get("/me", summary="Who the current token belongs to")
def me(principal: Principal = Depends(current_principal)) -> PrincipalBody:
    return _principal_body(principal)

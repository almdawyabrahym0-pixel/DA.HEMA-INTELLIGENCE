"""Login, logout and identity of the current principal."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.deps import bearer_token, current_principal, get_db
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
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)
    organization_id: uuid.UUID | None = None


def _principal_body(principal: Principal) -> dict[str, object]:
    return {
        "user_id": str(principal.user_id),
        "email": principal.email,
        "organization_id": str(principal.organization_id),
        "role": principal.role_slug,
        "permissions": sorted(principal.permissions),
    }


@router.post("/login", summary="Exchange credentials for a session token")
def login(payload: LoginRequest, request: Request, session: Session = Depends(get_db)) -> dict:
    client = request.client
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
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail=str(error)
        ) from error
    except (AccountDisabledError, MembershipRequiredError) as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(error)
        ) from error

    return {
        "access_token": token,
        "token_type": "bearer",
        "expires_at": expires_at.isoformat(),
        "principal": _principal_body(principal),
    }


@router.post("/logout", summary="Revoke the current session")
def logout_route(
    token: str = Depends(bearer_token), session: Session = Depends(get_db)
) -> dict[str, bool]:
    return {"revoked": logout(session, token)}


@router.get("/me", summary="Who the current token belongs to")
def me(principal: Principal = Depends(current_principal)) -> dict:
    return _principal_body(principal)

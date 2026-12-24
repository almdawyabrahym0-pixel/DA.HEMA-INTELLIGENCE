"""Shared FastAPI dependencies: database session, bearer token, principal."""

from __future__ import annotations

from collections.abc import Iterator

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.modules.identity.access import Principal, enforce_permission
from app.modules.identity.auth import InvalidSessionError, resolve_principal


def get_db(request: Request) -> Iterator[Session]:
    session = request.app.state.session_factory()
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


# Declaring the scheme (not just reading the header) is what puts the
# Authorize button on the Swagger page, so a token can be pasted there once.
bearer_scheme = HTTPBearer(auto_error=False, description="Paste the access_token from /api/v1/auth/login")


def bearer_token(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:
    token = (credentials.credentials if credentials else "").strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="missing bearer token",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return token


def current_principal(
    token: str = Depends(bearer_token), session: Session = Depends(get_db)
) -> Principal:
    try:
        return resolve_principal(session, token)
    except InvalidSessionError as error:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(error),
            headers={"WWW-Authenticate": "Bearer"},
        ) from error


def require_permission(code: str):
    """Dependency factory: the caller must hold ``code``."""

    def dependency(
        principal: Principal = Depends(current_principal),
        session: Session = Depends(get_db),
    ) -> Principal:
        try:
            enforce_permission(session, principal, code)
        except PermissionError as error:
            # The refusal itself is evidence, so it is committed before the
            # request is rejected; otherwise the rollback would erase it.
            session.commit()
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail=str(error)
            ) from error
        return principal

    return dependency

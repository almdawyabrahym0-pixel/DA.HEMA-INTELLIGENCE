"""Shared FastAPI dependencies: database session, bearer token, principal."""

from __future__ import annotations

from collections.abc import Iterator

import hashlib
import hmac
import secrets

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


_CSRF_LABEL = b"dahema-csrf-v1"


def csrf_value_for(token: str) -> str:
    """The CSRF value for a session: derived from the session token itself.

    It used to be derived from the deployment's secret key, and that broke
    every open session on a redeploy: a host without a mounted volume rewrites
    the secret file at start-up, so the session stayed valid (sessions live in
    the database) while the CSRF cookie issued under the old key stopped
    matching. Reads worked, the pages loaded, and every write answered 403
    "missing or invalid CSRF token" until the person signed out and in again
    (BUG-QA-007).

    The session token is a per-session secret that only the server and the
    browser's httpOnly cookie hold, so a value derived from it is unique to
    that session, cannot be forged for another one, and outlives a redeploy.
    The derived value gives nothing away about the token: HMAC is one-way.
    """

    return hmac.new(token.encode("utf-8"), _CSRF_LABEL, hashlib.sha256).hexdigest()


def expected_csrf_for(token: str) -> str:
    return csrf_value_for(token)


SESSION_COOKIE = "dahema_session"
CSRF_COOKIE = "dahema_csrf"
CSRF_HEADER = "X-CSRF-Token"
UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})

# Declaring the scheme (not just reading the header) is what puts the
# Authorize button on the Swagger page, so a token can be pasted there once.
bearer_scheme = HTTPBearer(auto_error=False, description="Paste the access_token from /api/v1/auth/login")


def login_csrf(request: Request) -> None:
    """A sign-in must echo the CSRF cookie the sign-in page handed out.

    Every other write is protected by the session-derived token in
    ``bearer_token``. A login has no session yet, so it uses the plain
    double-submit pair instead: the value in the ``dahema_csrf`` cookie has to
    come back in the ``X-CSRF-Token`` header. Without this a page on another
    site could sign a visitor into an account the attacker controls, and the
    visitor would then be typing their data into someone else's workspace
    (BUG-QA-005).
    """

    if request.method not in UNSAFE_METHODS:
        return
    expected = request.cookies.get(CSRF_COOKIE, "")
    # A caller with no CSRF cookie has no cookie surface to attack: that is an
    # API client using the bearer token, not a browser. A browser always has
    # the cookie, because the sign-in page hands it out before the form is
    # submitted, and a page on another site can neither read nor suppress it.
    if not expected:
        return
    sent = request.headers.get(CSRF_HEADER, "")
    if not (sent and secrets.compare_digest(sent, expected)):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="missing or invalid CSRF token",
        )


def bearer_token(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> str:
    """The session token, from the Authorization header or from the session cookie.

    The browser never sees the token: it lives in an httpOnly cookie, so a
    script on the page cannot read it. Requests that ride on that cookie are
    state-changing only with the CSRF token that was issued alongside it, which
    a cross-site page cannot read or set. API clients keep using the bearer
    header, and those requests are not cookie-authenticated, so they need no
    CSRF token.
    """

    token = (credentials.credentials if credentials else "").strip()
    from_cookie = False
    if not token:
        token = (request.cookies.get(SESSION_COOKIE) or "").strip()
        from_cookie = True
    if token and from_cookie and request.method in UNSAFE_METHODS:
        sent = request.headers.get(CSRF_HEADER, "")
        if not (sent and secrets.compare_digest(sent, expected_csrf_for(token))):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="missing or invalid CSRF token",
            )
    if token:
        request.state.auth_source = "cookie" if from_cookie else "bearer"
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

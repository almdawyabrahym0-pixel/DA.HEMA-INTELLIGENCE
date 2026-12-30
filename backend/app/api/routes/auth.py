"""Login, logout and identity of the current principal."""

from __future__ import annotations

import re

import uuid

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.text import lang_from
from app.api.deps import (
    CSRF_COOKIE,
    SESSION_COOKIE,
    csrf_value_for,
    bearer_token,
    current_principal,
    get_db,
    login_csrf,
)
from app.core.ratelimit import (
    shared_check as rate_check,
    shared_record as rate_record,
    shared_reset as rate_reset,
)
from app.modules.identity.access import Principal
from app.modules.identity.auth import (
    AccountDisabledError,
    AuthError,
    ClaimRefusedError,
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
    InvalidResetTokenError,
    MembershipRequiredError,
    RESET_TTL_MINUTES,
    confirm_password_reset,
    login_user,
    logout,
    register_account,
    request_password_reset,
)

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s.]+(\.[^@\s.]+)+$")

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


def _issue_session(response: Response, token: str) -> None:
    """Put the session and its CSRF partner on the response.

    One place, because login and sign-up must behave identically: the session
    token is httpOnly so page JavaScript cannot read it, and a separate readable
    CSRF cookie is paired with it for state-changing requests.
    """

    settings = get_settings()
    response.set_cookie(
        SESSION_COOKIE,
        token,
        httponly=True,
        samesite=settings.cookie_samesite,
        path="/",
        max_age=43200,
        secure=settings.cookie_secure,
    )
    response.set_cookie(
        CSRF_COOKIE,
        csrf_value_for(token),
        httponly=False,
        samesite=settings.cookie_samesite,
        path="/",
        max_age=43200,
        secure=settings.cookie_secure,
    )


@router.post("/login", summary="Exchange credentials for a session token")
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_db),
    _csrf: None = Depends(login_csrf),
) -> LoginResponse:
    client = request.client
    # Counted in the database, so a restart does not clear the counters and two
    # workers on the same database count the same attempts.
    rate_check(session, request, "login", payload.email)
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
        rate_record(session, request, "login", payload.email)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail=str(error)
        ) from error
    except (AccountDisabledError, MembershipRequiredError) as error:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail=str(error)
        ) from error

    rate_reset(session, request, "login", payload.email)
    # The session token goes into an httpOnly cookie: the page's own JavaScript
    # can never read it. A separate, readable CSRF cookie is paired with it and
    # must come back in the X-CSRF-Token header on every state-changing request.
    # secure=True is the right setting as soon as the app is served over HTTPS.
    _issue_session(response, token)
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


class PasswordResetRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320, examples=["owner@example.com"])


class PasswordResetAccepted(BaseModel):
    status: str = "accepted"
    message: str
    mail_sent: bool


class PasswordResetConfirm(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str = Field(min_length=10, max_length=256)


class PasswordResetDone(BaseModel):
    status: str = "password_changed"
    sessions_revoked: bool = True


class PasswordResetAvailability(BaseModel):
    mail: bool


@router.get(
    "/password-reset/available",
    summary="Whether this installation can send a reset link",
)
def password_reset_available() -> PasswordResetAvailability:
    """The reset page asks this before it promises anything.

    With no sender configured there is no way to deliver a link, so the page says
    so plainly instead of showing a form whose only outcome is silence. The day a
    sender is configured the same page goes back to the real flow.
    """

    from app.modules.notifications import email as mail

    return PasswordResetAvailability(mail=bool(mail.configured()))


@router.post(
    "/password-reset/request",
    status_code=status.HTTP_202_ACCEPTED,
    summary="Ask for a password reset link",
)
def password_reset_request(
    payload: PasswordResetRequest,
    request: Request,
    session: Session = Depends(get_db),
) -> PasswordResetAccepted:
    """Always answer the same way, whether or not the address has an account.

    The link is mailed when a mail transport is configured. It is never
    returned in the response and never written to the log.
    """

    client = request.client
    rate_check(session, request, "password_reset_request", payload.email)
    rate_record(session, request, "password_reset_request", payload.email)

    token, _user_id = request_password_reset(
        session, email=payload.email, ip_address=client.host if client else None
    )
    session.commit()

    mail_sent = False
    if token:
        mail_sent = _mail_reset_link(payload.email, token, str(request.base_url))

    return PasswordResetAccepted(
        message=(
            "If that address has an account, a reset link is on its way. "
            f"The link works once and expires in {RESET_TTL_MINUTES} minutes."
        ),
        mail_sent=mail_sent,
    )


def reset_link(base_url: str, token: str, public_base_url: str = "") -> str:
    """The absolute link a reset email carries.

    ``DAHEMA_PUBLIC_BASE_URL`` wins when it is set. Behind a proxy the request's
    own host can be the internal one, and a link built from it would not open for
    the person who receives the mail.
    """

    root = (public_base_url or base_url or "").rstrip("/")
    return root + "/reset?token=" + token


def _mail_reset_link(email: str, token: str, base_url: str) -> bool:
    """Send the link if this installation can send mail. Never raises."""

    from email.message import EmailMessage

    from app.modules.notifications import email as mail

    try:
        if not mail.configured():
            return False
        settings = get_settings()
        sender = mail.sender_address(settings)
        link = reset_link(base_url, token, getattr(settings, "public_base_url", "") or "")
        message = EmailMessage()
        message["From"] = sender
        message["To"] = email
        message["Subject"] = "Reset your DA.HEMA Intelligence password"
        message.set_content(
            "Someone asked to reset the password for this address.\n\n"
            + link
            + "\n\nThe link works once and expires in "
            + str(RESET_TTL_MINUTES)
            + " minutes. If this was not you, ignore this message and your password stays as it is.\n"
        )
        mail.send(message)
        return True
    except Exception:  # a mail failure must not reveal whether the account exists
        return False


@router.post("/password-reset/confirm", summary="Set a new password from a reset link")
def password_reset_confirm(
    payload: PasswordResetConfirm,
    request: Request,
    session: Session = Depends(get_db),
) -> PasswordResetDone:
    """A reset token is a credential, so guessing one costs an attempt.

    The counter is keyed on the address and the last characters of the token:
    a wrong guess is counted, a right one clears it. Nothing here reveals
    whether a token exists.
    """

    rate_check(session, request, "password_reset_confirm")
    try:
        confirm_password_reset(session, token=payload.token, new_password=payload.new_password)
    except InvalidResetTokenError as error:
        session.rollback()
        rate_record(session, request, "password_reset_confirm")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    rate_reset(session, request, "password_reset_confirm")
    session.commit()
    return PasswordResetDone()


class SignupRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=200, examples=["Nour Hassan"])
    email: str = Field(min_length=3, max_length=320, examples=["nour@example.com"])

    @field_validator("email")
    @classmethod
    def _valid_email(cls, value: str) -> str:
        """A typo here locks the person out of their own account, and it used to
        reach the database and surface as "Unexpected server error" in English
        (launch check, item 4)."""
        text = value.strip()
        if not _EMAIL_RE.match(text):
            raise ValueError("That email address is not valid.")
        return text.lower()
    password: str = Field(min_length=10, max_length=256, examples=["a long passphrase"])
    organization_name: str | None = Field(default=None, max_length=200)
    claim_token: str | None = Field(default=None, max_length=200)


@router.post(
    "/signup",
    status_code=status.HTTP_201_CREATED,
    summary="Create an account, its own organisation, and sign in",
)
def signup(
    payload: SignupRequest,
    request: Request,
    response: Response,
    session: Session = Depends(get_db),
) -> LoginResponse:
    """A visitor becomes an owner of a brand new organisation.

    Nothing is shared with any existing organisation: the account is created with
    its own, and this person is its owner. Rate limited per address so one client
    cannot mass-create accounts.
    """

    client = request.client
    host = client.host if client else None
    # Two counters: one address cannot mass-create accounts, and a wrong
    # break-glass token costs an attempt of its own.
    rate_check(session, request, "signup", payload.email)
    rate_record(session, request, "signup", payload.email)
    if payload.claim_token:
        rate_check(session, request, "owner_claim", "signup")

    try:
        register_account(
            session,
            email=payload.email,
            full_name=payload.full_name,
            password=payload.password,
            organization_name=payload.organization_name,
            ip_address=host,
            claim_token=payload.claim_token,
            language=lang_from(request.cookies),
        )
    except EmailAlreadyRegisteredError as error:
        session.rollback()
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error
    except ClaimRefusedError as error:
        session.rollback()
        if payload.claim_token:
            rate_record(session, request, "owner_claim", "signup")
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(error)) from error
    except AuthError as error:
        session.rollback()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(error)) from error
    session.commit()

    token, principal, expires_at = login_user(
        session,
        email=payload.email,
        password=payload.password,
        ip_address=host,
        user_agent=request.headers.get("user-agent"),
    )
    session.commit()
    _issue_session(response, token)
    return LoginResponse(
        access_token=token,
        token_type="bearer",
        expires_at=expires_at.isoformat(),
        principal=_principal_body(principal),
    )

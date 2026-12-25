"""Accounts, login, sessions and logout.

Sessions are server-side rows holding only a SHA-256 hash of the token, so a
session can be revoked and a stolen database cannot be replayed as a login.
"""

from __future__ import annotations

import hashlib
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.audit.service import record_audit
from app.modules.identity.access import Principal, principal_for_membership
from app.modules.identity.models import PasswordResetToken, Membership, Organization, Role, User, UserSession
from app.modules.identity.security import hash_password, verify_password

SESSION_TTL = timedelta(hours=12)


class AuthError(Exception):
    """Base class for authentication failures."""


class InvalidCredentialsError(AuthError):
    pass


class AccountDisabledError(AuthError):
    pass


class MembershipRequiredError(AuthError):
    pass


class InvalidSessionError(AuthError):
    pass


class AccountNotFoundError(AuthError):
    pass


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_utc(value: datetime) -> datetime:
    """SQLite returns naive datetimes even for timezone-aware columns."""
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def normalize_email(email: str) -> str:
    normalized = email.strip().lower()
    if "@" not in normalized or normalized.startswith("@") or normalized.endswith("@"):
        raise ValueError(f"not an email address: {email!r}")
    return normalized


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_user(
    session: Session,
    *,
    email: str,
    full_name: str,
    password: str,
    is_superadmin: bool = False,
    actor_user_id: uuid.UUID | None = None,
    organization_id: uuid.UUID | None = None,
) -> User:
    user = User(
        email=normalize_email(email),
        full_name=full_name.strip(),
        password_hash=hash_password(password),
        is_superadmin=is_superadmin,
    )
    session.add(user)
    session.flush()
    record_audit(
        session,
        action="user.created",
        entity_type="user",
        entity_id=user.id,
        organization_id=organization_id,
        actor_user_id=actor_user_id,
        payload={"email": user.email},
    )
    return user


def _system_role(session: Session, slug: str) -> Role:
    role = session.scalar(
        select(Role).where(Role.organization_id.is_(None), Role.slug == slug)
    )
    if role is None:
        raise MembershipRequiredError(
            f"system role {slug!r} is not seeded; run scripts/seed_reference_data.py"
        )
    return role


def create_organization(
    session: Session, *, name: str, slug: str, owner: User, role_slug: str = "owner"
) -> Organization:
    organization = Organization(name=name.strip(), slug=slug.strip().lower())
    session.add(organization)
    session.flush()

    membership = Membership(
        organization_id=organization.id,
        user_id=owner.id,
        role_id=_system_role(session, role_slug).id,
        status="active",
    )
    session.add(membership)
    session.flush()

    record_audit(
        session,
        action="organization.created",
        entity_type="organization",
        entity_id=organization.id,
        organization_id=organization.id,
        actor_user_id=owner.id,
        payload={"slug": organization.slug},
    )
    record_audit(
        session,
        action="membership.created",
        entity_type="membership",
        entity_id=membership.id,
        organization_id=organization.id,
        actor_user_id=owner.id,
        payload={"user_id": str(owner.id), "role": role_slug},
    )
    return organization


def add_member(
    session: Session,
    *,
    organization: Organization,
    user: User,
    role_slug: str,
    actor_user_id: uuid.UUID | None = None,
) -> Membership:
    membership = Membership(
        organization_id=organization.id,
        user_id=user.id,
        role_id=_system_role(session, role_slug).id,
        status="active",
    )
    session.add(membership)
    session.flush()
    record_audit(
        session,
        action="membership.created",
        entity_type="membership",
        entity_id=membership.id,
        organization_id=organization.id,
        actor_user_id=actor_user_id,
        payload={"user_id": str(user.id), "role": role_slug},
    )
    return membership


def login_user(
    session: Session,
    *,
    email: str,
    password: str,
    organization_id: uuid.UUID | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> tuple[str, Principal, datetime]:
    """Verify credentials and open a server-side session."""
    user = session.scalar(select(User).where(User.email == normalize_email(email)))

    if user is None or not verify_password(user.password_hash, password):
        record_audit(
            session,
            action="auth.login_failed",
            entity_type="user",
            entity_id=normalize_email(email),
            ip_address=ip_address,
            user_agent=user_agent,
            payload={"reason": "invalid_credentials"},
        )
        raise InvalidCredentialsError("invalid email or password")

    if not user.is_active:
        record_audit(
            session,
            action="auth.login_failed",
            entity_type="user",
            entity_id=user.id,
            ip_address=ip_address,
            user_agent=user_agent,
            payload={"reason": "account_disabled"},
        )
        raise AccountDisabledError("account is disabled")

    statement = select(Membership).where(
        Membership.user_id == user.id, Membership.status == "active"
    )
    if organization_id is not None:
        statement = statement.where(Membership.organization_id == organization_id)
    membership = session.scalars(statement.order_by(Membership.created_at)).first()
    if membership is None:
        record_audit(
            session,
            action="auth.login_failed",
            entity_type="user",
            entity_id=user.id,
            ip_address=ip_address,
            user_agent=user_agent,
            payload={"reason": "no_active_membership"},
        )
        raise MembershipRequiredError("no active membership for this organisation")

    token = secrets.token_urlsafe(32)
    expires_at = _now() + SESSION_TTL
    session.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_token(token),
            created_at=_now(),
            expires_at=expires_at,
            ip_address=ip_address,
            user_agent=(user_agent or "")[:255] or None,
        )
    )
    user.last_login_at = _now()
    session.flush()

    principal = principal_for_membership(session, membership)
    record_audit(
        session,
        action="auth.login",
        entity_type="user",
        entity_id=user.id,
        organization_id=membership.organization_id,
        actor_user_id=user.id,
        ip_address=ip_address,
        user_agent=user_agent,
        payload={"role": principal.role_slug},
    )
    return token, principal, expires_at


def resolve_principal(session: Session, token: str) -> Principal:
    """Turn a bearer token into a principal, or fail loudly."""
    from app.modules.identity.api_keys import ApiKeyError, principal_for_key

    try:
        keyed = principal_for_key(session, token)
    except ApiKeyError as error:
        raise InvalidSessionError(str(error)) from error
    if keyed is not None:
        return keyed
    record = session.scalar(
        select(UserSession).where(UserSession.token_hash == hash_token(token))
    )
    if record is None or record.revoked_at is not None:
        raise InvalidSessionError("session is not valid")
    if _as_utc(record.expires_at) <= _now():
        raise InvalidSessionError("session has expired")

    user = session.get(User, record.user_id)
    if user is None or not user.is_active:
        raise InvalidSessionError("account is not active")

    membership = session.scalars(
        select(Membership).where(
            Membership.user_id == user.id, Membership.status == "active"
        ).order_by(Membership.created_at)
    ).first()
    if membership is None:
        raise InvalidSessionError("no active membership")

    return principal_for_membership(session, membership)


def logout(session: Session, token: str) -> bool:
    """Revoke one session. Returns False when the token was never valid."""
    record = session.scalar(
        select(UserSession).where(UserSession.token_hash == hash_token(token))
    )
    if record is None or record.revoked_at is not None:
        return False
    record.revoked_at = _now()
    session.flush()
    record_audit(
        session,
        action="auth.logout",
        entity_type="user",
        entity_id=record.user_id,
        actor_user_id=record.user_id,
    )
    return True


def reset_password(
    session: Session,
    *,
    email: str,
    new_password: str,
    actor_user_id: uuid.UUID | None = None,
) -> User:
    """Replace a password and close every live session for that account."""
    user = session.scalar(select(User).where(User.email == normalize_email(email)))
    if user is None:
        raise AccountNotFoundError(f"no account for {email}")
    user.password_hash = hash_password(new_password)
    session.flush()
    revoked = revoke_all_sessions(session, user.id)
    record_audit(
        session,
        action="user.password_reset",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=actor_user_id,
        payload={"sessions_revoked": revoked},
    )
    return user


def revoke_all_sessions(session: Session, user_id: uuid.UUID) -> int:
    """Revoke every live session for a user, for example after a password change."""
    records = session.scalars(
        select(UserSession).where(
            UserSession.user_id == user_id, UserSession.revoked_at.is_(None)
        )
    ).all()
    revoked = 0
    for record in records:
        if _as_utc(record.expires_at) > _now():
            record.revoked_at = _now()
            revoked += 1
    session.flush()
    if revoked:
        record_audit(
            session,
            action="auth.sessions_revoked",
            entity_type="user",
            entity_id=user_id,
            actor_user_id=user_id,
            payload={"count": revoked},
        )
    return revoked


RESET_TTL_MINUTES = 60


class InvalidResetTokenError(AuthError):
    """The reset token is unknown, already used, or past its expiry."""


def request_password_reset(
    session: Session, *, email: str, ip_address: str | None = None
) -> tuple[str | None, uuid.UUID | None]:
    """Create a single-use reset token for an active account.

    Returns ``(token, user_id)`` when the account exists, and ``(None, None)``
    when it does not. The caller must answer the same way in both cases, so the
    endpoint cannot be used to find out which addresses have accounts.
    """

    user = session.scalar(select(User).where(User.email == normalize_email(email)))
    if user is None:
        return None, None

    # Every earlier link stops working the moment a new one is asked for, so a
    # forwarded or shoulder-surfed link cannot outlive the request that made it.
    for previous in session.scalars(
        select(PasswordResetToken).where(
            PasswordResetToken.user_id == user.id,
            PasswordResetToken.used_at.is_(None),
        )
    ).all():
        previous.used_at = _now()

    token = secrets.token_urlsafe(32)
    session.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=hash_token(token),
            expires_at=_now() + timedelta(minutes=RESET_TTL_MINUTES),
        )
    )
    session.flush()
    record_audit(
        session,
        action="auth.password_reset_requested",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=None,
        payload={"ip_address": ip_address},
    )
    return token, user.id


def confirm_password_reset(session: Session, *, token: str, new_password: str) -> User:
    """Set a new password from a valid token and close every live session."""

    record = session.scalar(
        select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(token))
    )
    if record is None or record.used_at is not None:
        raise InvalidResetTokenError("This reset link is not valid. Ask for a new one.")
    if _as_utc(record.expires_at) <= _now():
        raise InvalidResetTokenError("This reset link has expired. Ask for a new one.")

    user = session.get(User, record.user_id)
    if user is None or not user.is_active:
        raise InvalidResetTokenError("This reset link is not valid. Ask for a new one.")

    user.password_hash = hash_password(new_password)
    record.used_at = _now()
    session.flush()
    revoked = revoke_all_sessions(session, user.id)
    record_audit(
        session,
        action="user.password_reset",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=None,
        payload={"via": "self_service_token", "sessions_revoked": revoked},
    )
    return user


class EmailAlreadyRegisteredError(AuthError):
    """An account already exists for that address."""


def _free_slug(session: Session, base: str) -> str:
    """A slug nobody holds yet, so two people signing up with similar names work."""

    cleaned = re.sub(r"[^a-z0-9]+", "-", base.strip().lower()).strip("-")[:48] or "workspace"
    candidate = cleaned
    for _ in range(20):
        taken = session.scalar(select(Organization.id).where(Organization.slug == candidate))
        if taken is None:
            return candidate
        candidate = cleaned + "-" + secrets.token_hex(3)
    raise AuthError("Could not find a free workspace name. Try a different name.")


def register_account(
    session: Session,
    *,
    email: str,
    full_name: str,
    password: str,
    organization_name: str | None = None,
    ip_address: str | None = None,
) -> tuple[User, Organization]:
    """Create a person, their own organisation, and their ownership of it.

    A new account never joins an existing organisation: it gets a fresh one, with
    this person as its owner, so nothing belonging to anyone else is reachable
    from it.
    """

    normalized = normalize_email(email)
    existing = session.scalar(select(User).where(User.email == normalized))
    if existing is not None:
        raise EmailAlreadyRegisteredError("An account already exists for that address.")

    display_name = (full_name or "").strip() or normalized.split("@")[0]
    workspace_name = (organization_name or "").strip() or (display_name + "'s workspace")

    user = create_user(
        session, email=normalized, full_name=display_name, password=password
    )
    organization = create_organization(
        session,
        name=workspace_name,
        slug=_free_slug(session, normalized.split("@")[0]),
        owner=user,
    )
    record_audit(
        session,
        action="auth.signup",
        entity_type="user",
        entity_id=user.id,
        organization_id=organization.id,
        actor_user_id=user.id,
        payload={"ip_address": ip_address, "self_service": True},
    )
    return user, organization

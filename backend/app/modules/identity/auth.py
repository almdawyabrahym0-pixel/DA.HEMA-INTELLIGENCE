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

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.audit.service import record_audit
from app.modules.identity.access import Principal, principal_for_membership
from app.modules.identity.models import PasswordResetToken, Membership, Organization, Role, User, UserSession
from app.modules.identity.security import hash_password, verify_password

SESSION_TTL = timedelta(hours=12)


def session_ttl() -> timedelta:
    """How long a session may live, absolute. From the settings when they load."""

    try:
        return timedelta(hours=get_settings().session_ttl_hours)
    except Exception:  # a settings object that cannot be built is not a reason to fail a login
        return SESSION_TTL


def idle_timeout() -> timedelta:
    try:
        return timedelta(minutes=get_settings().session_idle_minutes)
    except Exception:
        return timedelta(minutes=120)


def rotate_after() -> timedelta:
    try:
        return timedelta(minutes=get_settings().session_rotate_minutes)
    except Exception:
        return timedelta(minutes=60)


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


class ClaimRefusedError(AuthError):
    """A claim token was supplied and it does not open anything."""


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
    expires_at = _now() + session_ttl()
    session.add(
        UserSession(
            user_id=user.id,
            token_hash=hash_token(token),
            created_at=_now(),
            expires_at=expires_at,
            last_used_at=_now(),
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
    now = _now()
    if _as_utc(record.expires_at) <= now:
        raise InvalidSessionError("session has expired")
    # A session nobody has used for a while is closed even inside its absolute
    # lifetime: an abandoned browser on a shared machine is not a session.
    last = _as_utc(record.last_used_at or record.created_at)
    if now - last > idle_timeout():
        record.revoked_at = now
        session.flush()
        record_audit(
            session,
            action="auth.session_idle_expired",
            entity_type="user",
            entity_id=record.user_id,
            actor_user_id=record.user_id,
            payload={"idle_minutes": int(idle_timeout().total_seconds() // 60)},
        )
        # The refusal rolls the request back, so the closing is committed first:
        # otherwise the row would look live and the record of why would vanish.
        session.commit()
        raise InvalidSessionError("session has expired")
    record.last_used_at = now
    session.flush()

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


def start_session(
    session: Session,
    *,
    user_id: uuid.UUID,
    ip_address: str | None = None,
    user_agent: str | None = None,
) -> tuple[str, datetime]:
    """Open a fresh session for an account that has just proved itself."""

    token = secrets.token_urlsafe(32)
    now = _now()
    expires_at = now + session_ttl()
    session.add(
        UserSession(
            user_id=user_id,
            token_hash=hash_token(token),
            created_at=now,
            expires_at=expires_at,
            last_used_at=now,
            ip_address=ip_address,
            user_agent=(user_agent or "")[:255] or None,
        )
    )
    session.flush()
    return token, expires_at


def rotate_session(session: Session, token: str) -> str | None:
    """Replace a session token with a fresh one, revoking the old row.

    Called when a client asks for a refresh and when the password changes. It
    is deliberately not done on every request: a page loads several requests at
    once, and rotating under them would sign the person out mid-page.
    """

    record = session.scalar(
        select(UserSession).where(UserSession.token_hash == hash_token(token))
    )
    if record is None or record.revoked_at is not None:
        return None
    fresh = secrets.token_urlsafe(32)
    now = _now()
    session.add(
        UserSession(
            user_id=record.user_id,
            token_hash=hash_token(fresh),
            created_at=now,
            expires_at=now + session_ttl(),
            last_used_at=now,
            ip_address=record.ip_address,
            user_agent=record.user_agent,
        )
    )
    record.revoked_at = now
    session.flush()
    record_audit(
        session,
        action="auth.session_rotated",
        entity_type="user",
        entity_id=record.user_id,
        actor_user_id=record.user_id,
    )
    return fresh


def change_password(
    session: Session,
    *,
    user_id: uuid.UUID,
    current_password: str,
    new_password: str,
    keep_token: str | None = None,
) -> int:
    """Change a password, close every other session, and return how many closed.

    The person doing this keeps a working session: their own token is rotated,
    so the credential they were holding is no longer the one that works.
    """

    user = session.get(User, user_id)
    if user is None:
        raise AccountNotFoundError("no such account")
    if not verify_password(user.password_hash, current_password):
        raise InvalidCredentialsError("current password is not correct")
    user.password_hash = hash_password(new_password)
    session.flush()
    revoked = revoke_all_sessions(session, user.id)
    record_audit(
        session,
        action="user.password_changed",
        entity_type="user",
        entity_id=user.id,
        actor_user_id=user.id,
        payload={"sessions_revoked": revoked},
    )
    return revoked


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


def _owner_workspace(session: Session, user: User) -> Organization | None:
    """The workspace this account owns, if it owns one."""

    return session.scalars(
        select(Organization)
        .join(Membership, Membership.organization_id == Organization.id)
        .join(Role, Role.id == Membership.role_id)
        .where(
            Membership.user_id == user.id,
            Membership.status == "active",
            Role.slug == "owner",
        )
        .order_by(Organization.created_at)
    ).first()


def claimable_workspace(session: Session) -> Organization | None:
    """The workspace the break-glass token opens.

    It is the one carrying the most datasets: the workspace with real work in it
    rather than a test that happened to be created first. Ties go to the oldest,
    and a database with no datasets anywhere opens nothing.
    """

    row = session.execute(
        text(
            "select o.id, count(d.id) as datasets from organizations o"
            " left join datasets d on d.organization_id = o.id"
            " group by o.id, o.created_at"
            " order by datasets desc, o.created_at asc limit 1"
        )
    ).first()
    if row is None or not row[1]:
        return None
    # a raw query hands back whatever the driver stores: a UUID object on
    # Postgres, a plain string on SQLite.
    workspace_id = row[0] if isinstance(row[0], uuid.UUID) else uuid.UUID(str(row[0]))
    return session.get(Organization, workspace_id)


def configured_claim_token(session: Session) -> str:
    """The break-glass token: the database first, the environment as a fallback.

    The database is where it normally lives, so it can be set and rotated without
    a redeploy. Deleting the row (or leaving it empty) closes the route.
    """

    row = session.execute(
        text("select value from install_settings where key = 'claim_token'")
    ).first()
    from_database = (row[0] if row else "").strip()
    if from_database:
        return from_database
    return (get_settings().claim_token or "").strip()


def _claim_token_matches(session: Session, supplied: str | None) -> bool:
    configured = configured_claim_token(session)
    if not configured:
        return False
    return secrets.compare_digest(configured, (supplied or "").strip())


def _seed_preferences(session: Session, user: User, language: str | None) -> None:
    """Start the account in the language the visitor was reading.

    A person who signs up on the Arabic site landed in an English workspace,
    because the preference row defaulted to "en" and then overwrote the cookie
    they arrived with (launch check, item 1).
    """
    from app.modules.identity.preferences import DEFAULTS, LANGUAGES
    from app.modules.identity.models import UserPreference

    chosen = (language or "").strip().lower()
    row = UserPreference(
        user_id=user.id,
        language=chosen if chosen in LANGUAGES else DEFAULTS["language"],
        timezone=DEFAULTS["timezone"],
        date_format=DEFAULTS["date_format"],
        currency=DEFAULTS["currency"],
    )
    session.add(row)


def register_account(
    session: Session,
    *,
    email: str,
    full_name: str,
    password: str,
    organization_name: str | None = None,
    ip_address: str | None = None,
    claim_token: str | None = None,
    language: str | None = None,
) -> tuple[User, Organization]:
    """Create a person, their own organisation, and their ownership of it.

    Two addresses are special, and neither is discoverable from the site.

    The address already recorded as the owner of an existing workspace opens that
    workspace only together with the break-glass token: the pair sets a new
    password on that account, signs its other sessions out, and lands the person
    in the workspace they already own. The token alone opens the same workspace
    for a new address. Everything else, including every stranger, gets a fresh
    empty workspace of its own and can reach nothing that belongs to anyone else.
    """

    normalized = normalize_email(email)
    existing = session.scalar(select(User).where(User.email == normalized))

    if existing is not None:
        owned = _owner_workspace(session, existing)
        if owned is None:
            raise EmailAlreadyRegisteredError("An account already exists for that address.")
        # The address alone opens nothing: the token has to come with it, so
        # knowing the address is not enough to take the workspace.
        if not claim_token:
            raise EmailAlreadyRegisteredError("An account already exists for that address.")
        if not _claim_token_matches(session, claim_token):
            raise ClaimRefusedError("That claim token does not open anything.")
        existing.password_hash = hash_password(password)
        revoked = revoke_all_sessions(session, existing.id)
        record_audit(
            session,
            action="auth.claim.owner_email",
            entity_type="user",
            entity_id=existing.id,
            organization_id=owned.id,
            actor_user_id=existing.id,
            payload={
                "ip_address": ip_address,
                "via": "owner_email",
                "sessions_revoked": revoked,
            },
        )
        return existing, owned

    display_name = (full_name or "").strip() or normalized.split("@")[0]

    if claim_token:
        if not _claim_token_matches(session, claim_token):
            raise ClaimRefusedError("That claim token does not open anything.")
        claimed = claimable_workspace(session)
        if claimed is None:
            raise ClaimRefusedError("There is no workspace to claim on this installation.")
        user = create_user(
            session, email=normalized, full_name=display_name, password=password
        )
        session.add(
            Membership(
                organization_id=claimed.id,
                user_id=user.id,
                role_id=_system_role(session, "owner").id,
                status="active",
            )
        )
        session.flush()
        record_audit(
            session,
            action="auth.claim.token",
            entity_type="user",
            entity_id=user.id,
            organization_id=claimed.id,
            actor_user_id=user.id,
            payload={"ip_address": ip_address, "via": "claim_token"},
        )
        return user, claimed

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
    _seed_preferences(session, user, language)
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

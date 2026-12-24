"""Invitations: invite someone by email, and let them accept it themselves.

The invitation carries a random token. Only its hash is stored, so a leaked
database does not hand anyone a working invite link. Accepting creates the user
if they are new, or attaches the existing account to the organisation if they
already have one, then marks the invitation used.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.audit.service import record_audit
from app.modules.identity.access import Principal, enforce_permission
from app.modules.identity.auth import add_member, create_user
from app.modules.identity.models import Invitation, Membership, Organization, Role, User

INVITE_TTL_DAYS = 7


class InvitationError(ValueError):
    """The invitation cannot be created, or cannot be accepted."""


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def create_invitation(
    session: Session,
    principal: Principal,
    *,
    email: str,
    role_slug: str = "viewer",
) -> tuple[Invitation, str]:
    """Create an invitation and return it with its one-time token."""

    enforce_permission(session, principal, "user.manage", entity_type="invitation")

    normalized = email.strip().lower()
    if "@" not in normalized:
        raise InvitationError("That does not look like an email address.")

    role = session.scalar(
        select(Role).where(Role.organization_id.is_(None), Role.slug == role_slug)
    )
    if role is None:
        raise InvitationError(f"Unknown role: {role_slug}")
    if role_slug == "owner":
        raise InvitationError("Ownership is transferred, not invited.")

    existing_member = session.scalar(
        select(Membership)
        .join(User, User.id == Membership.user_id)
        .where(
            Membership.organization_id == principal.organization_id,
            User.email == normalized,
        )
    )
    if existing_member is not None:
        raise InvitationError("That person is already a member of this organisation.")

    token = secrets.token_urlsafe(32)
    invitation = Invitation(
        organization_id=principal.organization_id,
        email=normalized,
        role_id=role.id,
        token_hash=_hash(token),
        invited_by_user_id=principal.user_id,
        expires_at=_now() + timedelta(days=INVITE_TTL_DAYS),
    )
    session.add(invitation)
    session.flush()
    record_audit(
        session,
        action="invitation.created",
        entity_type="invitation",
        entity_id=invitation.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"email": normalized, "role": role_slug},
    )
    session.commit()
    return invitation, token


def list_invitations(session: Session, principal: Principal) -> list[Invitation]:
    enforce_permission(session, principal, "user.manage", entity_type="invitation")
    return list(
        session.scalars(
            select(Invitation)
            .where(
                Invitation.organization_id == principal.organization_id,
                Invitation.accepted_at.is_(None),
            )
            .order_by(Invitation.created_at.desc())
        )
    )


def revoke_invitation(session: Session, principal: Principal, invitation_id: uuid.UUID) -> None:
    enforce_permission(session, principal, "user.manage", entity_type="invitation")
    invitation = session.scalar(
        select(Invitation).where(
            Invitation.id == invitation_id,
            Invitation.organization_id == principal.organization_id,
        )
    )
    if invitation is None:
        raise InvitationError("Invitation not found.")
    session.delete(invitation)
    record_audit(
        session,
        action="invitation.revoked",
        entity_type="invitation",
        entity_id=invitation_id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"email": invitation.email},
    )
    session.commit()


def _usable(session: Session, token: str) -> Invitation:
    invitation = session.scalar(select(Invitation).where(Invitation.token_hash == _hash(token)))
    if invitation is None:
        raise InvitationError("This invitation link is not valid.")
    if invitation.accepted_at is not None:
        raise InvitationError("This invitation has already been used.")
    expires_at = invitation.expires_at
    if expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if expires_at < _now():
        raise InvitationError("This invitation has expired.")
    return invitation


def preview(session: Session, token: str) -> dict[str, object]:
    """What the acceptance page may show: who invited whom, and until when."""

    invitation = _usable(session, token)
    organization = session.get(Organization, invitation.organization_id)
    role = session.get(Role, invitation.role_id)
    return {
        "email": invitation.email,
        "organization": organization.name if organization else "",
        "role": role.slug if role else "",
        "expires_at": invitation.expires_at.isoformat(),
    }


def accept(
    session: Session,
    token: str,
    *,
    full_name: str,
    password: str,
) -> tuple[User, Organization]:
    """Accept an invitation: create the account if needed, then join the organisation."""

    invitation = _usable(session, token)
    organization = session.get(Organization, invitation.organization_id)
    role = session.get(Role, invitation.role_id)
    if organization is None or role is None:
        raise InvitationError("The invitation no longer points at a live organisation.")

    user = session.scalar(select(User).where(User.email == invitation.email))
    created = False
    if user is None:
        user = create_user(
            session,
            email=invitation.email,
            full_name=full_name,
            password=password,
            organization_id=organization.id,
        )
        created = True

    already = session.scalar(
        select(Membership).where(
            Membership.organization_id == organization.id,
            Membership.user_id == user.id,
        )
    )
    if already is None:
        add_member(
            session,
            organization=organization,
            user=user,
            role_slug=role.slug,
            actor_user_id=invitation.invited_by_user_id,
        )

    invitation.accepted_at = _now()
    record_audit(
        session,
        action="invitation.accepted",
        entity_type="invitation",
        entity_id=invitation.id,
        organization_id=organization.id,
        actor_user_id=user.id,
        payload={"email": invitation.email, "role": role.slug, "account_created": created},
    )
    session.commit()
    return user, organization

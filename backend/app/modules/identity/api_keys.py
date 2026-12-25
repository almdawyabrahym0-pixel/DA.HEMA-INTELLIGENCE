"""API keys: a machine's credential, scoped and revocable.

A key is shown once, at the moment it is made, and only its hash is stored. The
prefix is kept so a person can tell two keys apart in a list without either key
being readable again.

Two limits are deliberate. A read key carries only the permissions that end in
``.read``, so it cannot change anything. No key carries ``decision.approve``:
a recommendation is accepted by a person, and that is the one rule the whole
decision module is built on.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.audit.service import record_audit
from app.modules.identity.access import Principal, enforce_permission
from app.modules.identity.models import ApiKey, Membership, User

PREFIX = "dhk_"
READ = "read"
WRITE = "write"
SCOPES = (READ, WRITE)
NEVER_GRANTED = frozenset({"decision.approve"})
# Everything that changes something. A read key gets none of these, and the
# list is written out rather than inferred from a suffix because some reading
# permissions are not named .read (listing datasets needs data.import).
CHANGING = frozenset(
    {
        "data.import",
        "inventory.write",
        "procurement.write",
        "production.write",
        "organization.manage",
        "user.manage",
        "role.manage",
        "forecast.run",
        "optimization.run",
        "decision.approve",
    }
)


class ApiKeyNotFoundError(LookupError):
    """No such key in the caller's organisation."""


class ApiKeyError(ValueError):
    """The key cannot be made or used as asked."""


def _hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def create(
    session: Session, principal: Principal, *, name: str, scope: str = READ
) -> tuple[ApiKey, str]:
    """Make a key and return it once, with its secret."""
    enforce_permission(session, principal, "user.manage", entity_type="api_key")
    if scope not in SCOPES:
        raise ApiKeyError("Scope must be read or write.")
    secret = PREFIX + secrets.token_urlsafe(32)
    key = ApiKey(
        organization_id=principal.organization_id,
        name=name.strip()[:120],
        prefix=secret[:12],
        key_hash=_hash(secret),
        scope=scope,
        created_by_user_id=principal.user_id,
    )
    session.add(key)
    session.flush()
    record_audit(
        session,
        action="api_key.created",
        entity_type="api_key",
        entity_id=key.id,
        organization_id=principal.organization_id,
        actor_user_id=principal.user_id,
        payload={"name": key.name, "scope": key.scope, "prefix": key.prefix},
    )
    session.commit()
    return key, secret


def list_keys(session: Session, principal: Principal) -> list[ApiKey]:
    enforce_permission(session, principal, "user.read", entity_type="api_key")
    statement = (
        select(ApiKey)
        .where(ApiKey.organization_id == principal.organization_id)
        .order_by(ApiKey.created_at.desc())
    )
    return list(session.scalars(statement))


def revoke(session: Session, principal: Principal, key_id: uuid.UUID) -> ApiKey:
    enforce_permission(session, principal, "user.manage", entity_type="api_key")
    key = session.get(ApiKey, key_id)
    if key is None or key.organization_id != principal.organization_id:
        raise ApiKeyNotFoundError("key not found")
    if key.revoked_at is None:
        key.revoked_at = datetime.now(timezone.utc)
        record_audit(
            session,
            action="api_key.revoked",
            entity_type="api_key",
            entity_id=key.id,
            organization_id=principal.organization_id,
            actor_user_id=principal.user_id,
            payload={"name": key.name, "prefix": key.prefix},
        )
        session.commit()
    return key


def principal_for_key(session: Session, secret: str) -> Principal | None:
    """Resolve a key to a principal, or None when the string is not a key."""
    if not secret.startswith(PREFIX):
        return None
    key = session.scalar(select(ApiKey).where(ApiKey.key_hash == _hash(secret)))
    if key is None or key.revoked_at is not None:
        raise ApiKeyError("This API key is not valid.")
    if key.expires_at is not None and key.expires_at.replace(tzinfo=timezone.utc) <= datetime.now(timezone.utc):
        raise ApiKeyError("This API key has expired.")
    creator = session.get(User, key.created_by_user_id) if key.created_by_user_id else None
    if creator is None or not creator.is_active:
        raise ApiKeyError("The person who made this key is no longer active.")
    membership = session.scalars(
        select(Membership).where(
            Membership.user_id == creator.id, Membership.status == "active"
        )
    ).first()
    if membership is None:
        raise ApiKeyError("The person who made this key is no longer a member.")
    from app.modules.identity.access import principal_for_membership

    owner_principal = principal_for_membership(session, membership)
    permissions = set(owner_principal.permissions) - NEVER_GRANTED
    if key.scope == READ:
        permissions = {code for code in permissions if code not in CHANGING}
    key.last_used_at = datetime.now(timezone.utc)
    session.flush()
    return Principal(
        user_id=owner_principal.user_id,
        email=owner_principal.email,
        organization_id=owner_principal.organization_id,
        role_slug="api:" + key.scope,
        permissions=frozenset(permissions),
    )


def as_dict(key: ApiKey) -> dict[str, Any]:
    return {
        "id": str(key.id),
        "name": key.name,
        "prefix": key.prefix,
        "scope": key.scope,
        "created_at": key.created_at.isoformat(),
        "last_used_at": key.last_used_at.isoformat() if key.last_used_at else None,
        "revoked_at": key.revoked_at.isoformat() if key.revoked_at else None,
    }

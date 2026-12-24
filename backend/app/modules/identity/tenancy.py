"""Tenant scoping.

Every tenant-owned query goes through this helper, so a missing tenant is a
loud error rather than an unscoped query that returns another organisation's
rows.
"""

from __future__ import annotations

import uuid

from sqlalchemy import Select, select
from sqlalchemy.orm import Session


class TenantRequiredError(ValueError):
    """Raised when a tenant-owned operation has no organisation."""


def ensure_organization_id(organization_id: uuid.UUID | str | None) -> uuid.UUID:
    if organization_id is None or (isinstance(organization_id, str) and not organization_id.strip()):
        raise TenantRequiredError("an organisation id is required for this operation")
    if isinstance(organization_id, str):
        try:
            return uuid.UUID(organization_id)
        except ValueError as error:
            raise TenantRequiredError(f"invalid organisation id: {organization_id}") from error
    return organization_id


class TenantContext:
    """Scoped access for one authenticated organisation."""

    def __init__(self, organization_id: uuid.UUID | str | None) -> None:
        self.organization_id = ensure_organization_id(organization_id)

    def select(self, model) -> Select:
        """A SELECT restricted to this tenant's rows."""
        if not hasattr(model, "organization_id"):
            raise TenantRequiredError(
                f"{model.__name__} is not tenant-owned and cannot be scoped"
            )
        return select(model).where(model.organization_id == self.organization_id)

    def list(self, session: Session, model) -> list:
        return list(session.scalars(self.select(model)))

    def stamp(self, instance):
        """Attach this tenant to a new row, refusing to move another tenant's row."""
        existing = getattr(instance, "organization_id", None)
        if existing is not None and existing != self.organization_id:
            raise TenantRequiredError("refusing to write a row belonging to another organisation")
        instance.organization_id = self.organization_id
        return instance

"""Tenant scoping: a tenant must never see another tenant's rows."""

from __future__ import annotations

import uuid

import pytest
from sqlalchemy import select

from app.modules.identity.models import Branch, Permission
from app.modules.identity.tenancy import (
    TenantContext,
    TenantRequiredError,
    ensure_organization_id,
)


def test_missing_organization_is_rejected():
    with pytest.raises(TenantRequiredError):
        TenantContext(None)


def test_blank_organization_is_rejected():
    with pytest.raises(TenantRequiredError):
        ensure_organization_id("   ")


def test_malformed_organization_is_rejected():
    with pytest.raises(TenantRequiredError):
        ensure_organization_id("not-a-uuid")


def test_string_organization_is_accepted():
    value = uuid.uuid4()
    assert ensure_organization_id(str(value)) == value


def test_scoped_select_returns_only_this_tenant(session, make_org):
    acme = make_org(slug="acme")
    globex = make_org(slug="globex", name="Globex")
    session.add_all(
        [
            Branch(organization_id=acme.id, name="Acme Cairo", code="CAI"),
            Branch(organization_id=acme.id, name="Acme Giza", code="GIZ"),
            Branch(organization_id=globex.id, name="Globex Cairo", code="CAI"),
        ]
    )
    session.flush()

    acme_rows = TenantContext(acme.id).list(session, Branch)
    globex_rows = TenantContext(globex.id).list(session, Branch)

    assert {row.name for row in acme_rows} == {"Acme Cairo", "Acme Giza"}
    assert {row.name for row in globex_rows} == {"Globex Cairo"}


def test_scoped_select_can_be_filtered_further(session, make_org):
    acme = make_org()
    session.add(Branch(organization_id=acme.id, name="Cairo", code="CAI"))
    session.flush()

    context = TenantContext(acme.id)
    assert session.scalar(context.select(Branch).where(Branch.code == "CAI")) is not None
    assert session.scalar(context.select(Branch).where(Branch.code == "ALX")) is None


def test_stamp_attaches_the_tenant(session, make_org):
    acme = make_org()
    branch = Branch(name="Cairo", code="CAI")
    TenantContext(acme.id).stamp(branch)
    session.add(branch)
    session.flush()
    assert branch.organization_id == acme.id


def test_stamp_refuses_to_move_another_tenants_row(session, make_org):
    acme = make_org(slug="acme")
    globex = make_org(slug="globex", name="Globex")
    branch = Branch(organization_id=acme.id, name="Cairo", code="CAI")
    session.add(branch)
    session.flush()

    with pytest.raises(TenantRequiredError):
        TenantContext(globex.id).stamp(branch)


def test_scoping_a_model_that_is_not_tenant_owned_is_refused():
    with pytest.raises(TenantRequiredError):
        TenantContext(uuid.uuid4()).select(Permission)


def test_scoped_select_cannot_be_built_without_a_tenant(session, make_org):
    acme = make_org()
    session.add(Branch(organization_id=acme.id, name="Cairo", code="CAI"))
    session.flush()

    with pytest.raises(TenantRequiredError):
        TenantContext(None).select(Branch)
    # an unscoped select is still possible, which is exactly why the helper exists
    assert len(list(session.scalars(select(Branch)))) == 1

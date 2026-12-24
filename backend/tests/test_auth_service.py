"""Accounts, login, sessions and logout."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.modules.audit.models import AuditLog
from app.modules.identity.auth import (
    AccountDisabledError,
    InvalidCredentialsError,
    InvalidSessionError,
    MembershipRequiredError,
    create_organization,
    create_user,
    login_user,
    logout,
    resolve_principal,
    revoke_all_sessions,
)
from app.modules.identity.models import Membership, UserSession


def _audit_actions(session) -> list[str]:
    return list(session.scalars(select(AuditLog.action).order_by(AuditLog.created_at)))


def test_create_user_normalises_the_email(session, seeded):
    user = create_user(
        session, email="  Owner@Acme.TEST ", full_name="Owner", password="correct horse battery"
    )
    assert user.email == "owner@acme.test"
    assert "user.created" in _audit_actions(session)


def test_create_user_rejects_a_non_email(session, seeded):
    with pytest.raises(ValueError):
        create_user(session, email="not-an-email", full_name="X", password="correct horse battery")


def test_login_returns_a_principal_with_the_role_permissions(session, seeded):
    user = create_user(
        session, email="owner@acme.test", full_name="Owner", password="correct horse battery"
    )
    organization = create_organization(session, name="Acme", slug="acme", owner=user)

    token, principal, expires_at = login_user(
        session, email="owner@acme.test", password="correct horse battery"
    )

    assert token and len(token) > 20
    assert principal.organization_id == organization.id
    assert principal.role_slug == "owner"
    assert "organization.manage" in principal.permissions
    assert expires_at > datetime.now(timezone.utc)
    assert "auth.login" in _audit_actions(session)


def test_login_rejects_a_wrong_password_and_records_it(session, seeded):
    user = create_user(
        session, email="owner@acme.test", full_name="Owner", password="correct horse battery"
    )
    create_organization(session, name="Acme", slug="acme", owner=user)

    with pytest.raises(InvalidCredentialsError):
        login_user(session, email="owner@acme.test", password="wrong password here")

    assert "auth.login_failed" in _audit_actions(session)


def test_login_rejects_an_unknown_email(session, seeded):
    with pytest.raises(InvalidCredentialsError):
        login_user(session, email="nobody@acme.test", password="correct horse battery")


def test_login_rejects_a_disabled_account(session, seeded):
    user = create_user(
        session, email="owner@acme.test", full_name="Owner", password="correct horse battery"
    )
    create_organization(session, name="Acme", slug="acme", owner=user)
    user.is_active = False
    session.flush()

    with pytest.raises(AccountDisabledError):
        login_user(session, email="owner@acme.test", password="correct horse battery")


def test_login_requires_an_active_membership(session, seeded):
    create_user(session, email="loner@acme.test", full_name="Loner", password="correct horse battery")
    with pytest.raises(MembershipRequiredError):
        login_user(session, email="loner@acme.test", password="correct horse battery")


def test_only_the_hash_of_the_token_is_stored(session, seeded):
    user = create_user(
        session, email="owner@acme.test", full_name="Owner", password="correct horse battery"
    )
    create_organization(session, name="Acme", slug="acme", owner=user)
    token, _, _ = login_user(session, email="owner@acme.test", password="correct horse battery")

    stored = session.scalars(select(UserSession)).all()
    assert len(stored) == 1
    assert stored[0].token_hash != token
    assert len(stored[0].token_hash) == 64


def test_resolve_principal_accepts_a_live_session_and_rejects_an_unknown_token(session, seeded):
    user = create_user(
        session, email="owner@acme.test", full_name="Owner", password="correct horse battery"
    )
    create_organization(session, name="Acme", slug="acme", owner=user)
    token, principal, _ = login_user(
        session, email="owner@acme.test", password="correct horse battery"
    )

    assert resolve_principal(session, token).user_id == principal.user_id
    with pytest.raises(InvalidSessionError):
        resolve_principal(session, "not-a-real-token")


def test_logout_revokes_the_session(session, seeded):
    user = create_user(
        session, email="owner@acme.test", full_name="Owner", password="correct horse battery"
    )
    create_organization(session, name="Acme", slug="acme", owner=user)
    token, _, _ = login_user(session, email="owner@acme.test", password="correct horse battery")

    assert logout(session, token) is True
    with pytest.raises(InvalidSessionError):
        resolve_principal(session, token)
    assert logout(session, token) is False  # already revoked
    assert "auth.logout" in _audit_actions(session)


def test_an_expired_session_is_rejected(session, seeded):
    user = create_user(
        session, email="owner@acme.test", full_name="Owner", password="correct horse battery"
    )
    create_organization(session, name="Acme", slug="acme", owner=user)
    token, _, _ = login_user(session, email="owner@acme.test", password="correct horse battery")

    record = session.scalars(select(UserSession)).one()
    record.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    session.flush()

    with pytest.raises(InvalidSessionError):
        resolve_principal(session, token)


def test_a_suspended_membership_ends_the_session(session, seeded):
    user = create_user(
        session, email="owner@acme.test", full_name="Owner", password="correct horse battery"
    )
    create_organization(session, name="Acme", slug="acme", owner=user)
    token, _, _ = login_user(session, email="owner@acme.test", password="correct horse battery")

    membership = session.scalars(select(Membership)).one()
    membership.status = "suspended"
    session.flush()

    with pytest.raises(InvalidSessionError):
        resolve_principal(session, token)


def test_revoke_all_sessions_closes_every_live_session(session, seeded):
    user = create_user(
        session, email="owner@acme.test", full_name="Owner", password="correct horse battery"
    )
    create_organization(session, name="Acme", slug="acme", owner=user)
    first, _, _ = login_user(session, email="owner@acme.test", password="correct horse battery")
    second, _, _ = login_user(session, email="owner@acme.test", password="correct horse battery")

    assert revoke_all_sessions(session, user.id) == 2
    for token in (first, second):
        with pytest.raises(InvalidSessionError):
            resolve_principal(session, token)

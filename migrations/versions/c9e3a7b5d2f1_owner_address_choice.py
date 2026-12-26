"""put the operator's own account on the workspace that holds the data

He signed up himself with the address he wants, which gave him an empty
workspace of his own. The data lives in the workspace created earlier. This
moves his membership onto that workspace as owner and removes the empty one his
sign-up made, so one account sees the data and there is nothing to choose
between.

Revision ID: c9e3a7b5d2f1
Revises: b8d2f6a4c1e7
Create Date: 2026-12-26 03:50:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "c9e3a7b5d2f1"
down_revision: str | None = "b8d2f6a4c1e7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OPERATOR_EMAIL = "da.hemaalmaadawi@gmail.com"
PREVIOUS_OWNER_EMAIL = "owner-address-set-by-environment"


def _one(bind, sql, params):
    return bind.execute(sa.text(sql), params).first()


def upgrade() -> None:
    bind = op.get_bind()

    operator = _one(
        bind, "select id from users where lower(email) = :email", {"email": OPERATOR_EMAIL}
    )
    if operator is None:
        print("[claim] the operator has no account on this database; nothing to do")
        return
    operator_id = operator[0]

    previous = _one(
        bind, "select id from users where lower(email) = :email", {"email": PREVIOUS_OWNER_EMAIL}
    )
    data_org = None
    if previous is not None:
        row = _one(
            bind,
            "select m.organization_id from memberships m join roles r on r.id = m.role_id"
            " where m.user_id = :user_id and r.slug = 'owner' order by m.created_at limit 1",
            {"user_id": previous[0]},
        )
        data_org = row[0] if row else None
    if data_org is None:
        row = _one(
            bind,
            "select o.id, count(d.id) as datasets from organizations o"
            " left join datasets d on d.organization_id = o.id"
            " group by o.id, o.created_at order by datasets desc, o.created_at asc limit 1",
            {},
        )
        data_org = row[0] if row and row[1] else None
    if data_org is None:
        print("[claim] no workspace with data was found; nothing to do")
        return

    already = _one(
        bind,
        "select id from memberships where user_id = :user_id and organization_id = :org",
        {"user_id": operator_id, "org": data_org},
    )
    if already is None:
        role = _one(bind, "select id from roles where organization_id is null and slug = 'owner'", {})
        if role is None:
            print("[claim] the owner role is not seeded; stopping")
            return
        bind.execute(
            sa.text(
                "insert into memberships (id, organization_id, user_id, role_id, status, created_at, updated_at)"
                " values (gen_random_uuid(), :org, :user_id, :role_id, 'active', now(), now())"
            ),
            {"org": data_org, "user_id": operator_id, "role_id": role[0]},
        )
        print("[claim] the operator is now an owner of the workspace that holds the data")

    empties = bind.execute(
        sa.text(
            "select o.id from organizations o"
            " where o.id <> :data_org"
            " and (select count(*) from memberships m where m.organization_id = o.id) = 1"
            " and exists (select 1 from memberships m2 where m2.organization_id = o.id and m2.user_id = :user_id)"
            " and (select count(*) from datasets d where d.organization_id = o.id) = 0"
            " and (select count(*) from reports r where r.organization_id = o.id) = 0"
            " and (select count(*) from decisions dc where dc.organization_id = o.id) = 0"
        ),
        {"data_org": data_org, "user_id": operator_id},
    ).all()
    for (empty_id,) in empties:
        bind.execute(sa.text("delete from memberships where organization_id = :org"), {"org": empty_id})
        bind.execute(sa.text("delete from organizations where id = :org"), {"org": empty_id})
        print("[claim] removed an empty workspace the sign-up created")


def downgrade() -> None:
    print("[claim] downgrade leaves the memberships as they are")

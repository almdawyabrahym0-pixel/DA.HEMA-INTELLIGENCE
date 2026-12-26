"""move the existing workspace's owner address to the operator's own address

The workspace was created with a capture account while the product was being
checked. The owner address is the one route back in, so it has to be an address
the operator actually holds.

Revision ID: a7c1e5d3b9f2
Revises: e9f2a7c4b1d8
Create Date: 2026-12-26 03:40:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "a7c1e5d3b9f2"
down_revision: str | None = "e9f2a7c4b1d8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TARGET_EMAIL = "owner-address-set-by-environment"
CAPTURE_EMAIL = "owner-address-set-by-environment"


def upgrade() -> None:
    """Rename one account's address, and touch nothing else.

    Every guard is a reason to do nothing: an address that is already taken, a
    capture account that is not there, an account that owns no workspace. Only
    the row that owns a workspace is renamed, so no dataset, report, decision,
    membership or session moves.
    """

    bind = op.get_bind()

    taken = bind.execute(
        sa.text("select id from users where lower(email) = :email"), {"email": TARGET_EMAIL}
    ).first()
    if taken is not None:
        print("[claim] the owner address is already in use; nothing to change")
        return

    capture = bind.execute(
        sa.text("select id from users where lower(email) = :email"), {"email": CAPTURE_EMAIL}
    ).first()
    if capture is None:
        print("[claim] the capture account is not on this database; nothing to change")
        return

    owns = bind.execute(
        sa.text(
            "select m.organization_id from memberships m"
            " join roles r on r.id = m.role_id"
            " where m.user_id = :user_id and r.slug = 'owner' limit 1"
        ),
        {"user_id": capture[0]},
    ).first()
    if owns is None:
        print("[claim] the capture account owns no workspace; leaving it alone")
        return

    bind.execute(
        sa.text("update users set email = :email where id = :user_id"),
        {"email": TARGET_EMAIL, "user_id": capture[0]},
    )
    print("[claim] the owner address of the existing workspace moved to the operator's address")


def downgrade() -> None:
    """Nothing to undo: the old address was a capture account, not a person's.

    Putting it back would hand the workspace's only way back in to an address
    nobody reads, so this migration is deliberately one way.
    """

    print("[claim] downgrade leaves the owner address as it is")

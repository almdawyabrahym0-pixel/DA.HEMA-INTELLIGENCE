"""a place to keep installation-wide settings, starting with the claim token

The break-glass token used to live only in the environment. It moves here so it
can be set and rotated from the database without a redeploy.

Revision ID: b8d2f6a4c1e7
Revises: a7c1e5d3b9f2
Create Date: 2026-12-26 03:55:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "b8d2f6a4c1e7"
down_revision: str | None = "a7c1e5d3b9f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "install_settings",
        sa.Column("key", sa.String(length=64), primary_key=True),
        sa.Column("value", sa.String(length=512), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_table("install_settings")

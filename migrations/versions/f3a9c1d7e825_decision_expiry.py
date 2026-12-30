"""decision expiry

A proposal now carries the date it stops being worth deciding, and the date it
was closed as expired.

Revision ID: f3a9c1d7e825
Revises: e7c1a4f9b2d6
Create Date: 2026-12-30 09:48:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f3a9c1d7e825"
down_revision: str | None = "e7c1a4f9b2d6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("decisions", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("decisions", sa.Column("expired_at", sa.DateTime(timezone=True), nullable=True))
    # The sweep asks for open proposals past their window, in one organisation.
    op.create_index(
        "ix_decisions_open_expiry", "decisions", ["organization_id", "status", "expires_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_decisions_open_expiry", table_name="decisions")
    op.drop_column("decisions", "expired_at")
    op.drop_column("decisions", "expires_at")

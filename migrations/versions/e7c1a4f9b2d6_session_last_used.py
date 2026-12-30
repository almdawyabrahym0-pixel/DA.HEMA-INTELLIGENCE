"""session last used at

A session now records when it was last used, so one nobody is using closes
after the idle timeout instead of living out its full twelve hours.

Revision ID: e7c1a4f9b2d6
Revises: d4b8e2c6a913
Create Date: 2026-12-30 09:20:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e7c1a4f9b2d6"
down_revision: str | None = "d4b8e2c6a913"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "sessions", sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("sessions", "last_used_at")

"""one webhook secret per row

Revision ID: e9f2a7c4b1d8
Revises: c7a1f3b9d2e5
Create Date: 2026-12-25 05:46:00.000000

BUG-009: nothing stopped two webhooks from holding the same signing secret.
With 32 random bytes a collision is vanishingly unlikely, but "unlikely" is not
a constraint, and two endpoints sharing a secret means one of them can forge the
other's signatures.

The migration refuses to run if the table already holds duplicates, rather than
silently rotating someone's secret or dropping rows: the operator is told how
many rows collide and can rotate them deliberately.
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = 'e9f2a7c4b1d8'
down_revision: str | None = 'c7a1f3b9d2e5'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    connection = op.get_bind()
    duplicates = connection.execute(
        sa.text(
            "SELECT COUNT(*) FROM ("
            "  SELECT secret FROM webhooks GROUP BY secret HAVING COUNT(*) > 1"
            ") AS shared"
        )
    ).scalar()
    if duplicates:
        raise RuntimeError(
            f"{duplicates} webhook secret(s) are shared by more than one endpoint. "
            "Rotate them (PUT the webhook to issue a new secret) and run the migration "
            "again. No data was changed."
        )
    op.create_index('ux_webhooks_secret', 'webhooks', ['secret'], unique=True)


def downgrade() -> None:
    op.drop_index('ux_webhooks_secret', table_name='webhooks')

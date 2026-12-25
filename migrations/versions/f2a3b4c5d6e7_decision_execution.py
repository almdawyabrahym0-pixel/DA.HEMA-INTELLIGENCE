"""decision execution: owner, states, outcome and revisions

Revision ID: f2a3b4c5d6e7
Revises: e1f2a3b4c5d6
Create Date: 2026-12-25 03:04:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = 'f2a3b4c5d6e7'
down_revision: str | None = 'e1f2a3b4c5d6'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table('decisions', schema=None) as batch_op:
        batch_op.add_column(sa.Column('assigned_to_name', sa.String(length=120), nullable=True))
        batch_op.add_column(sa.Column('assigned_to_user_id', sa.Uuid(), nullable=True))
        batch_op.add_column(sa.Column('started_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column('outcome_value', sa.Float(), nullable=True))
        batch_op.add_column(sa.Column('outcome_note', sa.Text(), nullable=True))
        batch_op.add_column(sa.Column('revision_count', sa.Integer(), nullable=False, server_default='0'))
        batch_op.create_foreign_key('fk_decisions_assigned_user', 'users', ['assigned_to_user_id'], ['id'], ondelete='SET NULL')

    op.create_table(
        'decision_revisions',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('decision_id', sa.Uuid(), nullable=False),
        sa.Column('revision', sa.Integer(), nullable=False),
        sa.Column('before', sa.JSON(), nullable=False),
        sa.Column('after', sa.JSON(), nullable=False),
        sa.Column('note', sa.Text(), nullable=True),
        sa.Column('changed_by_user_id', sa.Uuid(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['decision_id'], ['decisions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['changed_by_user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('decision_revisions', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_decision_revisions_decision_id'), ['decision_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('decision_revisions', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_decision_revisions_decision_id'))
    op.drop_table('decision_revisions')
    with op.batch_alter_table('decisions', schema=None) as batch_op:
        batch_op.drop_constraint('fk_decisions_assigned_user', type_='foreignkey')
        for column in ('revision_count', 'outcome_note', 'outcome_value', 'completed_at', 'started_at', 'assigned_to_user_id', 'assigned_to_name'):
            batch_op.drop_column(column)

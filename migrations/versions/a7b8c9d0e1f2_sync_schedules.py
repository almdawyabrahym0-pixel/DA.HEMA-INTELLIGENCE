"""scheduled synchronisation of a source into a dataset

Revision ID: a7b8c9d0e1f2
Revises: f6a7b8c9d0e1
Create Date: 2026-12-25 02:15:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = 'a7b8c9d0e1f2'
down_revision: str | None = 'f6a7b8c9d0e1'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'sync_schedules',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('organization_id', sa.Uuid(), nullable=False),
        sa.Column('source_id', sa.Uuid(), nullable=False),
        sa.Column('dataset_id', sa.Uuid(), nullable=False),
        sa.Column('created_by_user_id', sa.Uuid(), nullable=True),
        sa.Column('table_name', sa.String(length=200), nullable=True),
        sa.Column('query', sa.Text(), nullable=True),
        sa.Column('max_rows', sa.Integer(), nullable=False),
        sa.Column('interval_minutes', sa.Integer(), nullable=False),
        sa.Column('enabled', sa.Boolean(), nullable=False),
        sa.Column('last_run_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('next_run_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('last_status', sa.String(length=20), nullable=True),
        sa.Column('last_message', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['source_id'], ['data_sources.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['dataset_id'], ['datasets.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by_user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('sync_schedules', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_sync_schedules_organization_id'), ['organization_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_sync_schedules_source_id'), ['source_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_sync_schedules_dataset_id'), ['dataset_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_sync_schedules_next_run_at'), ['next_run_at'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('sync_schedules', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_sync_schedules_next_run_at'))
        batch_op.drop_index(batch_op.f('ix_sync_schedules_dataset_id'))
        batch_op.drop_index(batch_op.f('ix_sync_schedules_source_id'))
        batch_op.drop_index(batch_op.f('ix_sync_schedules_organization_id'))
    op.drop_table('sync_schedules')

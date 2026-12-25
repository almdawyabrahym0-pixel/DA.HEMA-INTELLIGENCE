"""user-defined KPIs and their version history

Revision ID: c9d0e1f2a3b4
Revises: b8c9d0e1f2a3
Create Date: 2026-12-25 02:36:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = 'c9d0e1f2a3b4'
down_revision: str | None = 'b8c9d0e1f2a3'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        'kpi_definitions',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('organization_id', sa.Uuid(), nullable=False),
        sa.Column('dataset_id', sa.Uuid(), nullable=False),
        sa.Column('created_by_user_id', sa.Uuid(), nullable=True),
        sa.Column('owner_name', sa.String(length=120), nullable=True),
        sa.Column('department', sa.String(length=120), nullable=True),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('unit', sa.String(length=20), nullable=True),
        sa.Column('spec', sa.JSON(), nullable=False),
        sa.Column('target', sa.Float(), nullable=True),
        sa.Column('direction', sa.String(length=20), nullable=False),
        sa.Column('warning_at', sa.Float(), nullable=True),
        sa.Column('critical_at', sa.Float(), nullable=True),
        sa.Column('current_version', sa.Integer(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['organization_id'], ['organizations.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['dataset_id'], ['datasets.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['created_by_user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('kpi_definitions', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_kpi_definitions_organization_id'), ['organization_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_kpi_definitions_dataset_id'), ['dataset_id'], unique=False)

    op.create_table(
        'kpi_versions',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('kpi_id', sa.Uuid(), nullable=False),
        sa.Column('version', sa.Integer(), nullable=False),
        sa.Column('snapshot', sa.JSON(), nullable=False),
        sa.Column('changed_by_user_id', sa.Uuid(), nullable=True),
        sa.Column('note', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['kpi_id'], ['kpi_definitions.id'], ondelete='CASCADE'),
        sa.ForeignKeyConstraint(['changed_by_user_id'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id'),
    )
    with op.batch_alter_table('kpi_versions', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_kpi_versions_kpi_id'), ['kpi_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('kpi_versions', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_kpi_versions_kpi_id'))
    op.drop_table('kpi_versions')
    with op.batch_alter_table('kpi_definitions', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_kpi_definitions_dataset_id'))
        batch_op.drop_index(batch_op.f('ix_kpi_definitions_organization_id'))
    op.drop_table('kpi_definitions')

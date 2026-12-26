"""deliberately does nothing

This revision exists only to keep the migration chain intact. It was written to
merge the operator's new account into the workspace created earlier, and he
decided against that: his own account and its own workspace are the ones he
wants, and the older workspace stays exactly as it is. Nothing here reads or
writes a row.

Revision ID: c9e3a7b5d2f1
Revises: b8d2f6a4c1e7
Create Date: 2026-12-26 03:50:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence


revision: str = "c9e3a7b5d2f1"
down_revision: str | None = "b8d2f6a4c1e7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    print("[claim] no data change: the older workspace is left untouched")


def downgrade() -> None:
    print("[claim] no data change")

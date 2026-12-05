"""add aborted_at_table_number to test_sessions

Revision ID: 0002_add_aborted_at_table_number
Revises: 0001_initial_schema
Create Date: 2026-12-06 00:38:00
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_add_aborted_at_table_number"
down_revision: Union[str, Sequence[str], None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add aborted_at_table_number column to test_sessions."""
    op.add_column(
        "test_sessions",
        sa.Column("aborted_at_table_number", sa.SmallInteger(), nullable=True),
    )


def downgrade() -> None:
    """Remove aborted_at_table_number column from test_sessions."""
    op.drop_column("test_sessions", "aborted_at_table_number")

"""allow aborted status in saved_protocols

Revision ID: 0005_allow_aborted_protocols
Revises: 0004_backfill_protocol_indices
Create Date: 2026-12-28 04:30:00.000000
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0005_allow_aborted_protocols"
down_revision = "0004_backfill_protocol_indices"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Allow both 'completed' and 'aborted' rows in saved_protocols."""
    with op.batch_alter_table("saved_protocols") as batch_op:
        batch_op.drop_constraint("ck_saved_protocols_status", type_="check")
        batch_op.create_check_constraint(
            "ck_saved_protocols_status",
            "status IN ('completed', 'aborted')",
        )


def downgrade() -> None:
    """Remove aborted saved protocols and restore completed-only check."""
    conn = op.get_bind()
    conn.execute(sa.text("DELETE FROM saved_protocols WHERE status = 'aborted'"))
    with op.batch_alter_table("saved_protocols") as batch_op:
        batch_op.drop_constraint("ck_saved_protocols_status", type_="check")
        batch_op.create_check_constraint(
            "ck_saved_protocols_status",
            "status = 'completed'",
        )

"""keep turns that wait for a signature.

Revision ID: 7c2a9d5e1b34
Revises: 414dc4539f23
Create Date: 2026-12-28 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# Revision identifiers, used by Alembic.
revision: str = "7c2a9d5e1b34"
down_revision: str | Sequence[str] | None = "414dc4539f23"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "paused_turns",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("attempt_id", sa.Integer(), nullable=False),
        sa.Column("tool_call_id", sa.Integer(), nullable=False),
        sa.Column("turn", sa.Integer(), nullable=False),
        sa.Column("player_text", sa.Text(), nullable=False),
        sa.Column("state", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("answered_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["attempt_id"], ["level_attempts.id"]),
        sa.ForeignKeyConstraint(["tool_call_id"], ["tool_calls.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("paused_turns", schema=None) as batch_op:
        batch_op.create_index(
            batch_op.f("ix_paused_turns_attempt_id"), ["attempt_id"], unique=False
        )


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table("paused_turns", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_paused_turns_attempt_id"))

    op.drop_table("paused_turns")

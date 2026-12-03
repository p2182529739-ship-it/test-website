"""Add exam_attempts focus-leave counters for soft anti-cheat."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261125_0035"
down_revision = "20261125_0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "exam_attempts",
        sa.Column(
            "focus_leave_count",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "exam_attempts",
        sa.Column(
            "last_focus_left_at",
            sa.DateTime(timezone=True),
            nullable=True,
        ),
    )
    op.create_check_constraint(
        "ck_exam_attempts_focus_leave_nonneg",
        "exam_attempts",
        "focus_leave_count >= 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_exam_attempts_focus_leave_nonneg",
        "exam_attempts",
        type_="check",
    )
    op.drop_column("exam_attempts", "last_focus_left_at")
    op.drop_column("exam_attempts", "focus_leave_count")

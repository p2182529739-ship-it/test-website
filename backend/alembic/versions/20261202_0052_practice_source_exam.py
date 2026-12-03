"""Practice sessions: optional source_exam_id for paper-based practice."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261202_0052"
down_revision = "20261202_0051"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "practice_sessions",
        sa.Column(
            "source_exam_id",
            sa.Integer(),
            sa.ForeignKey("exams.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index(
        "ix_practice_sessions_source_exam_id",
        "practice_sessions",
        ["source_exam_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_practice_sessions_source_exam_id", table_name="practice_sessions")
    op.drop_column("practice_sessions", "source_exam_id")

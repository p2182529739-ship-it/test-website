"""Add exams.scores_published for grade release control."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261124_0023"
down_revision = "20261124_0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "exams",
        sa.Column(
            "scores_published",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    # Keep historical published exams visible to students (no surprise score hide).
    op.execute(
        sa.text(
            "UPDATE exams SET scores_published = true "
            "WHERE status = 'PUBLISHED' AND deleted_at IS NULL"
        )
    )


def downgrade() -> None:
    op.drop_column("exams", "scores_published")

"""Add exam creation_mode and sitting_label for same-paper sittings."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261126_0042"
down_revision = "20261126_0041"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "exams",
        sa.Column(
            "creation_mode",
            sa.String(20),
            nullable=False,
            server_default="ORIGINAL",
        ),
    )
    op.add_column(
        "exams",
        sa.Column("sitting_label", sa.String(32), nullable=True),
    )
    op.create_check_constraint(
        "ck_exams_creation_mode",
        "exams",
        "creation_mode IN ('ORIGINAL', 'CLONE', 'SITTING')",
    )
    op.create_index("ix_exams_sitting_label", "exams", ["sitting_label"])

    # Prior clones (have source_exam_id) → CLONE; leave others ORIGINAL.
    op.execute(
        sa.text(
            "UPDATE exams SET creation_mode = 'CLONE' "
            "WHERE source_exam_id IS NOT NULL AND creation_mode = 'ORIGINAL'"
        )
    )


def downgrade() -> None:
    op.drop_index("ix_exams_sitting_label", table_name="exams")
    op.drop_constraint("ck_exams_creation_mode", "exams", type_="check")
    op.drop_column("exams", "sitting_label")
    op.drop_column("exams", "creation_mode")

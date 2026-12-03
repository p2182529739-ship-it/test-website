"""Add exam lineage fields and exam_category_links."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261126_0041"
down_revision = "20261126_0040"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "exams",
        sa.Column(
            "source_exam_id",
            sa.Integer(),
            sa.ForeignKey("exams.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "exams",
        sa.Column(
            "root_exam_id",
            sa.Integer(),
            sa.ForeignKey("exams.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_exams_source_exam_id", "exams", ["source_exam_id"])
    op.create_index("ix_exams_root_exam_id", "exams", ["root_exam_id"])

    # Existing exams become their own lineage root.
    op.execute(sa.text("UPDATE exams SET root_exam_id = id WHERE root_exam_id IS NULL"))

    op.create_table(
        "exam_category_links",
        sa.Column(
            "exam_id",
            sa.Integer(),
            sa.ForeignKey("exams.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "category_id",
            sa.Integer(),
            sa.ForeignKey("exam_categories.id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )
    op.create_index("ix_exam_category_links_category_id", "exam_category_links", ["category_id"])


def downgrade() -> None:
    op.drop_table("exam_category_links")
    op.drop_index("ix_exams_root_exam_id", table_name="exams")
    op.drop_index("ix_exams_source_exam_id", table_name="exams")
    op.drop_column("exams", "root_exam_id")
    op.drop_column("exams", "source_exam_id")

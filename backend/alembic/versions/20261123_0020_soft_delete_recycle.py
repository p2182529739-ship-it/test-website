"""Add soft-delete columns for questions and exams (recycle bin)."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261123_0020"
down_revision = "20261123_0019"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "questions",
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("questions", sa.Column("deleted_by", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_questions_deleted_by_users",
        "questions",
        "users",
        ["deleted_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_questions_deleted_at", "questions", ["deleted_at"])

    op.add_column(
        "exams",
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("exams", sa.Column("deleted_by", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_exams_deleted_by_users",
        "exams",
        "users",
        ["deleted_by"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index("ix_exams_deleted_at", "exams", ["deleted_at"])


def downgrade() -> None:
    op.drop_index("ix_exams_deleted_at", table_name="exams")
    op.drop_constraint("fk_exams_deleted_by_users", "exams", type_="foreignkey")
    op.drop_column("exams", "deleted_by")
    op.drop_column("exams", "deleted_at")
    op.drop_index("ix_questions_deleted_at", table_name="questions")
    op.drop_constraint("fk_questions_deleted_by_users", "questions", type_="foreignkey")
    op.drop_column("questions", "deleted_by")
    op.drop_column("questions", "deleted_at")

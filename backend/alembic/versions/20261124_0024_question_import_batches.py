"""Add question_import_batches and link reviews to batches."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261124_0024"
down_revision = "20261124_0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
    op.create_table(
        "question_import_batches",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source_name", sa.String(length=255), nullable=False),
        sa.Column("source_kind", sa.String(length=20), nullable=False, server_default="xlsx"),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="PENDING_CONFIRM"),
        sa.Column("total_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("valid_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duplicate_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("queued_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("errors", json_type, nullable=False, server_default=sa.text("'[]'::jsonb")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "source_kind IN ('xlsx', 'zip', 'docx', 'doc', 'pdf', 'txt', 'md')",
            name="ck_question_import_batches_source_kind",
        ),
        sa.CheckConstraint(
            "status IN ('PENDING_CONFIRM', 'COMPLETED', 'FAILED', 'CANCELLED')",
            name="ck_question_import_batches_status",
        ),
        sa.CheckConstraint("total_count >= 0", name="ck_question_import_batches_total"),
        sa.CheckConstraint("valid_count >= 0", name="ck_question_import_batches_valid"),
        sa.CheckConstraint("error_count >= 0", name="ck_question_import_batches_error"),
        sa.CheckConstraint("duplicate_count >= 0", name="ck_question_import_batches_dup"),
        sa.CheckConstraint("created_count >= 0", name="ck_question_import_batches_created"),
        sa.CheckConstraint("queued_count >= 0", name="ck_question_import_batches_queued"),
    )
    op.create_index("ix_question_import_batches_org_id", "question_import_batches", ["org_id"])
    op.create_index("ix_question_import_batches_created_by", "question_import_batches", ["created_by"])
    op.create_index("ix_question_import_batches_status", "question_import_batches", ["status"])
    op.create_index("ix_question_import_batches_created_at", "question_import_batches", ["created_at"])

    op.add_column(
        "question_import_reviews",
        sa.Column(
            "batch_id",
            sa.Integer(),
            sa.ForeignKey("question_import_batches.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_question_import_reviews_batch_id", "question_import_reviews", ["batch_id"])


def downgrade() -> None:
    op.drop_index("ix_question_import_reviews_batch_id", table_name="question_import_reviews")
    op.drop_column("question_import_reviews", "batch_id")
    op.drop_index("ix_question_import_batches_created_at", table_name="question_import_batches")
    op.drop_index("ix_question_import_batches_status", table_name="question_import_batches")
    op.drop_index("ix_question_import_batches_created_by", table_name="question_import_batches")
    op.drop_index("ix_question_import_batches_org_id", table_name="question_import_batches")
    op.drop_table("question_import_batches")

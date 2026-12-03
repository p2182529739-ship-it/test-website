"""User feedback tickets for supervisory review and reply."""

from alembic import op
import sqlalchemy as sa

revision = "20261117_0017"
down_revision = "20261114_0016"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "feedback_tickets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="OPEN"),
        sa.Column("reply", sa.Text(), nullable=True),
        sa.Column("replied_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("replied_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('OPEN','FIXING','DONE')",
            name="ck_feedback_tickets_status",
        ),
    )
    op.create_index("ix_feedback_tickets_org_id", "feedback_tickets", ["org_id"])
    op.create_index("ix_feedback_tickets_user_id", "feedback_tickets", ["user_id"])
    op.create_index("ix_feedback_tickets_status", "feedback_tickets", ["status"])
    op.create_index("ix_feedback_tickets_created_at", "feedback_tickets", ["created_at"])


def downgrade():
    op.drop_index("ix_feedback_tickets_created_at", table_name="feedback_tickets")
    op.drop_index("ix_feedback_tickets_status", table_name="feedback_tickets")
    op.drop_index("ix_feedback_tickets_user_id", table_name="feedback_tickets")
    op.drop_index("ix_feedback_tickets_org_id", table_name="feedback_tickets")
    op.drop_table("feedback_tickets")

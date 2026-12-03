"""Add admin registration review status fields."""

from alembic import op
import sqlalchemy as sa

revision = "20261114_0014"
down_revision = "20261114_0013"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "admins",
        sa.Column("status", sa.String(length=20), nullable=False, server_default="APPROVED"),
    )
    op.add_column(
        "admins",
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    op.add_column("admins", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("admins", sa.Column("reject_reason", sa.String(length=255), nullable=True))
    op.create_check_constraint(
        "ck_admins_status",
        "admins",
        "status IN ('PENDING', 'APPROVED', 'REJECTED')",
    )
    op.create_index("ix_admins_status", "admins", ["status"])
    # Existing admin rows keep APPROVED; ensure linked users remain active.
    op.execute(
        """
        UPDATE users
        SET is_active = true
        WHERE id IN (SELECT user_id FROM admins WHERE status = 'APPROVED')
        """
    )
    op.alter_column("admins", "status", server_default=None)


def downgrade():
    op.drop_index("ix_admins_status", table_name="admins")
    op.drop_constraint("ck_admins_status", "admins", type_="check")
    op.drop_column("admins", "reject_reason")
    op.drop_column("admins", "reviewed_at")
    op.drop_column("admins", "reviewed_by")
    op.drop_column("admins", "status")

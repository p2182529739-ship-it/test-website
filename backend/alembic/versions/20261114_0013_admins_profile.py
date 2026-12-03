"""Create admins profile table for administrator registration."""

from alembic import op
import sqlalchemy as sa

revision = "20261114_0013"
down_revision = "20261114_0012"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "admins",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("account", sa.String(length=50), nullable=False),
        sa.Column("real_name", sa.String(length=50), nullable=False),
        sa.Column("phone", sa.String(length=20), nullable=False),
        sa.Column("id_card", sa.String(length=18), nullable=False),
        sa.Column("department", sa.String(length=100), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_admins_user_id", "admins", ["user_id"], unique=True)
    op.create_index("ix_admins_account", "admins", ["account"], unique=True)
    op.create_index("ix_admins_phone", "admins", ["phone"], unique=True)
    op.create_index("ix_admins_id_card", "admins", ["id_card"], unique=True)


def downgrade():
    op.drop_index("ix_admins_id_card", table_name="admins")
    op.drop_index("ix_admins_phone", table_name="admins")
    op.drop_index("ix_admins_account", table_name="admins")
    op.drop_index("ix_admins_user_id", table_name="admins")
    op.drop_table("admins")

"""Add backward-compatible hierarchy fields to existing tags."""
from alembic import op
import sqlalchemy as sa

revision = "20261112_0004"
down_revision = "daecc0bd4fbb"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("tags", sa.Column("parent_id", sa.Integer(), nullable=True))
    op.add_column("tags", sa.Column("full_path", sa.String(1000), nullable=True))
    op.add_column("tags", sa.Column("depth", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("tags", sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("tags", sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.create_foreign_key("fk_tags_parent_id_tags", "tags", "tags", ["parent_id"], ["id"], ondelete="RESTRICT")
    op.create_index("ix_tags_parent_id", "tags", ["parent_id"])
    op.execute("UPDATE tags SET full_path = name WHERE full_path IS NULL")


def downgrade():
    op.drop_index("ix_tags_parent_id", table_name="tags")
    op.drop_constraint("fk_tags_parent_id_tags", "tags", type_="foreignkey")
    op.drop_column("tags", "is_active")
    op.drop_column("tags", "sort_order")
    op.drop_column("tags", "depth")
    op.drop_column("tags", "full_path")
    op.drop_column("tags", "parent_id")

"""Add reusable paper assembly templates and link generations to templates."""
from alembic import op
import sqlalchemy as sa

revision = "20261113_0008"
down_revision = "20261113_0007"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "paper_templates",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("rules", sa.JSON(), nullable=False),
        sa.Column("tag_ids", sa.JSON(), nullable=False),
        sa.Column("tag_match", sa.String(10), nullable=False, server_default="any"),
        sa.Column("difficulty_ratio", sa.JSON(), nullable=True),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_paper_templates_name", "paper_templates", ["name"])
    op.create_index("ix_paper_templates_is_default", "paper_templates", ["is_default"])
    op.add_column(
        "paper_generations",
        sa.Column("template_id", sa.Integer(), sa.ForeignKey("paper_templates.id", ondelete="SET NULL"), nullable=True),
    )
    op.add_column("paper_generations", sa.Column("preview_only", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade():
    op.drop_column("paper_generations", "preview_only")
    op.drop_column("paper_generations", "template_id")
    op.drop_index("ix_paper_templates_is_default", table_name="paper_templates")
    op.drop_index("ix_paper_templates_name", table_name="paper_templates")
    op.drop_table("paper_templates")

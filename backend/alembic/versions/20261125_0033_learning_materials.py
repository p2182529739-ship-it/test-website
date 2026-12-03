"""Add learning_materials for admin uploads visible to students."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261125_0033"
down_revision = "20261125_0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "learning_materials",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("original_name", sa.String(length=255), nullable=False),
        sa.Column("content_type", sa.String(length=120), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("storage_key", sa.String(length=128), nullable=False),
        sa.Column(
            "is_published",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
        sa.Column(
            "created_by",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("storage_key", name="uq_learning_materials_storage_key"),
        sa.CheckConstraint("size_bytes > 0", name="ck_learning_materials_size"),
    )
    op.create_index("ix_learning_materials_org_id", "learning_materials", ["org_id"])
    op.create_index(
        "ix_learning_materials_org_published_created",
        "learning_materials",
        ["org_id", "is_published", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_learning_materials_org_published_created",
        table_name="learning_materials",
    )
    op.drop_index("ix_learning_materials_org_id", table_name="learning_materials")
    op.drop_table("learning_materials")

"""Allow class_change_requests.from_class_id null for unassigned students."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261126_0045"
down_revision = "20261126_0044"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint(
        "class_change_requests_from_class_id_fkey",
        "class_change_requests",
        type_="foreignkey",
    )
    op.alter_column(
        "class_change_requests",
        "from_class_id",
        existing_type=sa.Integer(),
        nullable=True,
    )
    op.create_foreign_key(
        "class_change_requests_from_class_id_fkey",
        "class_change_requests",
        "classes",
        ["from_class_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    conn = op.get_bind()
    orphan = conn.execute(
        sa.text("SELECT count(*) FROM class_change_requests WHERE from_class_id IS NULL")
    ).scalar()
    if orphan:
        raise RuntimeError("Cannot downgrade: class_change_requests with null from_class_id exist")
    op.drop_constraint(
        "class_change_requests_from_class_id_fkey",
        "class_change_requests",
        type_="foreignkey",
    )
    op.alter_column(
        "class_change_requests",
        "from_class_id",
        existing_type=sa.Integer(),
        nullable=False,
    )
    op.create_foreign_key(
        "class_change_requests_from_class_id_fkey",
        "class_change_requests",
        "classes",
        ["from_class_id"],
        ["id"],
        ondelete="RESTRICT",
    )

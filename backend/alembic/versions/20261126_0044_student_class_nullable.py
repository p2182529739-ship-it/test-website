"""Allow students.class_id to be null after leaving a class."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261126_0044"
down_revision = "20261126_0043"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("students_class_id_fkey", "students", type_="foreignkey")
    op.alter_column(
        "students",
        "class_id",
        existing_type=sa.Integer(),
        nullable=True,
    )
    op.create_foreign_key(
        "students_class_id_fkey",
        "students",
        "classes",
        ["class_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade() -> None:
    # Refuse downgrade while unassigned students exist.
    conn = op.get_bind()
    orphan = conn.execute(sa.text("SELECT count(*) FROM students WHERE class_id IS NULL")).scalar()
    if orphan:
        raise RuntimeError("Cannot downgrade: students with null class_id exist")
    op.drop_constraint("students_class_id_fkey", "students", type_="foreignkey")
    op.alter_column(
        "students",
        "class_id",
        existing_type=sa.Integer(),
        nullable=False,
    )
    op.create_foreign_key(
        "students_class_id_fkey",
        "students",
        "classes",
        ["class_id"],
        ["id"],
        ondelete="RESTRICT",
    )

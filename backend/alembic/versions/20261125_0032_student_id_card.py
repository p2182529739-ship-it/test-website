"""Add optional id_card on students for grade exports."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261125_0032"
down_revision = "20261125_0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "students",
        sa.Column("id_card", sa.String(length=32), nullable=True),
    )
    op.create_index("ix_students_id_card", "students", ["id_card"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_students_id_card", table_name="students")
    op.drop_column("students", "id_card")

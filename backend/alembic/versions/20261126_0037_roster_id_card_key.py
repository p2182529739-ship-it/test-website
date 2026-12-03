"""Roster uniqueness by id_card; student_no optional on students/roster."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261126_0037"
down_revision = "20261126_0036"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "roster_students",
        "student_no",
        existing_type=sa.String(length=50),
        nullable=True,
    )
    op.drop_constraint("uq_roster_students_org_student_no", "roster_students", type_="unique")
    # Existing rows without id_card cannot participate in the new unique key.
    op.execute(
        sa.text(
            """
            UPDATE roster_students
            SET id_card = 'LEGACY-' || id::text
            WHERE id_card IS NULL OR btrim(id_card) = ''
            """
        )
    )
    op.alter_column(
        "roster_students",
        "id_card",
        existing_type=sa.String(length=32),
        nullable=False,
    )
    op.create_unique_constraint(
        "uq_roster_students_org_id_card",
        "roster_students",
        ["org_id", "id_card"],
    )

    op.alter_column(
        "students",
        "student_no",
        existing_type=sa.String(length=50),
        nullable=True,
    )


def downgrade() -> None:
    op.execute(
        sa.text(
            """
            UPDATE students
            SET student_no = COALESCE(NULLIF(btrim(student_no), ''), 'S' || id::text)
            WHERE student_no IS NULL OR btrim(student_no) = ''
            """
        )
    )
    op.alter_column(
        "students",
        "student_no",
        existing_type=sa.String(length=50),
        nullable=False,
    )

    op.drop_constraint("uq_roster_students_org_id_card", "roster_students", type_="unique")
    op.execute(
        sa.text(
            """
            UPDATE roster_students
            SET student_no = COALESCE(NULLIF(btrim(student_no), ''), 'R' || id::text)
            WHERE student_no IS NULL OR btrim(student_no) = ''
            """
        )
    )
    op.alter_column(
        "roster_students",
        "student_no",
        existing_type=sa.String(length=50),
        nullable=False,
    )
    op.alter_column(
        "roster_students",
        "id_card",
        existing_type=sa.String(length=32),
        nullable=True,
    )
    op.create_unique_constraint(
        "uq_roster_students_org_student_no",
        "roster_students",
        ["org_id", "student_no"],
    )

"""Add school/major on classes and student_exam_grades."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261125_0030"
down_revision = "20261125_0029"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("classes", sa.Column("school_name", sa.String(length=120), nullable=True))
    op.add_column("classes", sa.Column("major_name", sa.String(length=120), nullable=True))
    op.create_index(
        "ix_classes_org_school_major",
        "classes",
        ["org_id", "school_name", "major_name"],
    )

    op.add_column(
        "student_exam_grades",
        sa.Column("school_name", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "student_exam_grades",
        sa.Column("major_name", sa.String(length=120), nullable=True),
    )
    op.create_index(
        "ix_student_exam_grades_org_school_major",
        "student_exam_grades",
        ["org_id", "school_name", "major_name"],
    )

    # Backfill projection school/major from current class rows.
    op.execute(
        sa.text(
            """
            UPDATE student_exam_grades g
            SET school_name = c.school_name,
                major_name = c.major_name
            FROM classes c
            WHERE g.class_id = c.id
            """
        )
    )


def downgrade() -> None:
    op.drop_index(
        "ix_student_exam_grades_org_school_major",
        table_name="student_exam_grades",
    )
    op.drop_column("student_exam_grades", "major_name")
    op.drop_column("student_exam_grades", "school_name")
    op.drop_index("ix_classes_org_school_major", table_name="classes")
    op.drop_column("classes", "major_name")
    op.drop_column("classes", "school_name")

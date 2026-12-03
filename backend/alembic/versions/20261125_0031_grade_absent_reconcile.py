"""Support ABSENT grade rows + exam grades_reconciled_at."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261125_0031"
down_revision = "20261125_0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "exams",
        sa.Column("grades_reconciled_at", sa.DateTime(timezone=True), nullable=True),
    )

    op.add_column(
        "student_exam_grades",
        sa.Column("remark", sa.String(length=120), nullable=True),
    )

    # Allow absent rows without an attempt.
    op.alter_column(
        "student_exam_grades",
        "attempt_id",
        existing_type=sa.Integer(),
        nullable=True,
    )
    op.alter_column(
        "student_exam_grades",
        "submitted_at",
        existing_type=sa.DateTime(timezone=True),
        nullable=True,
    )

    op.drop_constraint(
        "ck_student_exam_grades_attempt_status",
        "student_exam_grades",
        type_="check",
    )
    op.create_check_constraint(
        "ck_student_exam_grades_attempt_status",
        "student_exam_grades",
        "attempt_status IN ('SUBMITTED', 'TIMED_OUT', 'ABSENT')",
    )

    op.drop_constraint(
        "ck_student_exam_grades_scoring_status",
        "student_exam_grades",
        type_="check",
    )
    op.create_check_constraint(
        "ck_student_exam_grades_scoring_status",
        "student_exam_grades",
        "scoring_status IN ('PENDING_GRADE', 'GRADED', 'PUBLISHED', 'ABSENT')",
    )

    # ABSENT rows must not carry a score or attempt; scored rows need an attempt.
    op.create_check_constraint(
        "ck_student_exam_grades_absent_shape",
        "student_exam_grades",
        """
        (attempt_status = 'ABSENT'
          AND scoring_status = 'ABSENT'
          AND attempt_id IS NULL
          AND total_score IS NULL)
        OR
        (attempt_status IN ('SUBMITTED', 'TIMED_OUT')
          AND attempt_id IS NOT NULL
          AND scoring_status IN ('PENDING_GRADE', 'GRADED', 'PUBLISHED'))
        """,
    )


def downgrade() -> None:
    op.drop_constraint(
        "ck_student_exam_grades_absent_shape",
        "student_exam_grades",
        type_="check",
    )
    op.drop_constraint(
        "ck_student_exam_grades_scoring_status",
        "student_exam_grades",
        type_="check",
    )
    op.create_check_constraint(
        "ck_student_exam_grades_scoring_status",
        "student_exam_grades",
        "scoring_status IN ('PENDING_GRADE', 'GRADED', 'PUBLISHED')",
    )
    op.drop_constraint(
        "ck_student_exam_grades_attempt_status",
        "student_exam_grades",
        type_="check",
    )
    op.create_check_constraint(
        "ck_student_exam_grades_attempt_status",
        "student_exam_grades",
        "attempt_status IN ('SUBMITTED', 'TIMED_OUT')",
    )

    # Remove ABSENT rows before restoring NOT NULL.
    op.execute("DELETE FROM student_exam_grades WHERE attempt_status = 'ABSENT'")

    op.alter_column(
        "student_exam_grades",
        "submitted_at",
        existing_type=sa.DateTime(timezone=True),
        nullable=False,
    )
    op.alter_column(
        "student_exam_grades",
        "attempt_id",
        existing_type=sa.Integer(),
        nullable=False,
    )
    op.drop_column("student_exam_grades", "remark")
    op.drop_column("exams", "grades_reconciled_at")

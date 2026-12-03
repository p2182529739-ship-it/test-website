"""Student exam grade read-projection (admin grade archive)."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class StudentExamGrade(Base):
    """Projection of a finalized attempt for cross-exam student grade lookup.

    Authoritative scores remain on exam_attempts / attempt_answers.
    This table never lives on students; one row per user × exam (final attempt).
    """

    __tablename__ = "student_exam_grades"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"),
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    student_id: Mapped[int | None] = mapped_column(
        ForeignKey("students.id", ondelete="SET NULL"),
        nullable=True,
    )
    exam_id: Mapped[int] = mapped_column(
        ForeignKey("exams.id", ondelete="CASCADE"),
        nullable=False,
    )
    attempt_id: Mapped[int | None] = mapped_column(
        ForeignKey("exam_attempts.id", ondelete="CASCADE"),
        nullable=True,
        unique=True,
    )

    exam_title: Mapped[str] = mapped_column(String(200), nullable=False)
    class_id: Mapped[int | None] = mapped_column(
        ForeignKey("classes.id", ondelete="SET NULL"),
        nullable=True,
    )
    class_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    school_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    major_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    student_no: Mapped[str] = mapped_column(String(64), nullable=False)
    student_name: Mapped[str] = mapped_column(String(120), nullable=False)

    attempt_status: Mapped[str] = mapped_column(String(20), nullable=False)
    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    total_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_score: Mapped[int] = mapped_column(Integer, nullable=False)
    scoring_status: Mapped[str] = mapped_column(String(20), nullable=False)
    objective_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    subjective_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pending_manual_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    remark: Mapped[str | None] = mapped_column(String(120), nullable=True)
    synced_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        UniqueConstraint("user_id", "exam_id", name="uq_student_exam_grades_user_exam"),
        CheckConstraint(
            "attempt_status IN ('SUBMITTED', 'TIMED_OUT', 'ABSENT')",
            name="ck_student_exam_grades_attempt_status",
        ),
        CheckConstraint(
            "scoring_status IN ('PENDING_GRADE', 'GRADED', 'PUBLISHED', 'ABSENT')",
            name="ck_student_exam_grades_scoring_status",
        ),
        CheckConstraint(
            "("
            "attempt_status = 'ABSENT' AND scoring_status = 'ABSENT' "
            "AND attempt_id IS NULL AND total_score IS NULL"
            ") OR ("
            "attempt_status IN ('SUBMITTED', 'TIMED_OUT') AND attempt_id IS NOT NULL "
            "AND scoring_status IN ('PENDING_GRADE', 'GRADED', 'PUBLISHED')"
            ")",
            name="ck_student_exam_grades_absent_shape",
        ),
        CheckConstraint("max_score >= 0", name="ck_student_exam_grades_max_score"),
        CheckConstraint(
            "pending_manual_count >= 0",
            name="ck_student_exam_grades_pending_manual",
        ),
        CheckConstraint(
            "total_score IS NULL OR total_score >= 0",
            name="ck_student_exam_grades_total_score",
        ),
        Index(
            "ix_student_exam_grades_org_user_submitted",
            "org_id",
            "user_id",
            "submitted_at",
        ),
        Index(
            "ix_student_exam_grades_org_exam_score",
            "org_id",
            "exam_id",
            "total_score",
        ),
        Index(
            "ix_student_exam_grades_org_class_exam",
            "org_id",
            "class_id",
            "exam_id",
        ),
        Index("ix_student_exam_grades_org_student_no", "org_id", "student_no"),
        Index(
            "ix_student_exam_grades_org_school_major",
            "org_id",
            "school_name",
            "major_name",
        ),
    )

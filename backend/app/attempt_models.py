
"""Exam attempts and student answers for D2."""

from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class ExamAttempt(Base):
    """One student's attempt at an exam."""

    __tablename__ = "exam_attempts"

    id: Mapped[int] = mapped_column(primary_key=True)

    exam_id: Mapped[int] = mapped_column(
        ForeignKey("exams.id", ondelete="RESTRICT"),
        nullable=False,
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
    )

    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="IN_PROGRESS"
    )

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    total_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    max_score: Mapped[int] = mapped_column(Integer, nullable=False)
    focus_leave_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_focus_left_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('IN_PROGRESS', 'SUBMITTED', 'TIMED_OUT')",
            name="ck_exam_attempts_status",
        ),
        CheckConstraint("max_score >= 0", name="ck_exam_attempts_max_score"),
        CheckConstraint(
            "total_score IS NULL OR "
            "(total_score >= 0 AND total_score <= max_score)",
            name="ck_exam_attempts_total_score",
        ),
        CheckConstraint(
            "focus_leave_count >= 0",
            name="ck_exam_attempts_focus_leave_nonneg",
        ),
        Index("ix_exam_attempts_user_exam", "user_id", "exam_id"),
        Index("ix_exam_attempts_status", "status"),
        Index("ix_exam_attempts_user_submitted", "user_id", "submitted_at"),
        Index("ix_exam_attempts_exam_status", "exam_id", "status"),
    )


class AttemptAnswer(Base):
    """An answer submitted or saved by a student for one exam question."""

    __tablename__ = "attempt_answers"

    id: Mapped[int] = mapped_column(primary_key=True)

    attempt_id: Mapped[int] = mapped_column(
        ForeignKey("exam_attempts.id", ondelete="CASCADE"),
        nullable=False,
    )
    exam_question_id: Mapped[int] = mapped_column(
        ForeignKey("exam_questions.id", ondelete="RESTRICT"),
        nullable=False,
    )

    # JSON supports strings, lists, booleans and other structured answers.
    answer: Mapped[dict | list | str | int | float | bool | None] = (
        mapped_column(JSON, nullable=True)
    )

    earned_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    is_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    judge_detail: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    grader_comment: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    graded_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    graded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        UniqueConstraint(
            "attempt_id",
            "exam_question_id",
            name="uq_attempt_answers_attempt_question",
        ),
        CheckConstraint(
            "earned_score IS NULL OR earned_score >= 0",
            name="ck_attempt_answers_earned_score",
        ),
        Index("ix_attempt_answers_attempt_id", "attempt_id"),
        Index("ix_attempt_answers_exam_question_id", "exam_question_id"),
    )

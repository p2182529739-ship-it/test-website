"""Independent homework entity (PTA-style), separate from exams and practice sets."""

from __future__ import annotations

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
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class Homework(Base):
    __tablename__ = "homeworks"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    starts_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    allow_late: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # Per-question formal SUBMIT cap; 0 = unlimited.
    max_submissions: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="DRAFT")
    created_by: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('DRAFT', 'PUBLISHED', 'CLOSED')",
            name="ck_homeworks_status",
        ),
        CheckConstraint("max_submissions >= 0", name="ck_homeworks_max_submissions"),
        Index("ix_homeworks_status", "status"),
    )


class HomeworkQuestion(Base):
    __tablename__ = "homework_questions"

    id: Mapped[int] = mapped_column(primary_key=True)
    homework_id: Mapped[int] = mapped_column(
        ForeignKey("homeworks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    question_id: Mapped[int] = mapped_column(
        ForeignKey("questions.id", ondelete="RESTRICT"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    score: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    # Frozen at publish time so bank edits do not affect in-flight homework.
    question_snapshot: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    __table_args__ = (
        UniqueConstraint(
            "homework_id", "position", name="uq_homework_questions_homework_position"
        ),
        UniqueConstraint(
            "homework_id", "question_id", name="uq_homework_questions_homework_question"
        ),
        CheckConstraint("position >= 1", name="ck_homework_questions_position"),
        CheckConstraint("score >= 0", name="ck_homework_questions_score"),
    )


class HomeworkAssignee(Base):
    __tablename__ = "homework_assignees"

    id: Mapped[int] = mapped_column(primary_key=True)
    homework_id: Mapped[int] = mapped_column(
        ForeignKey("homeworks.id", ondelete="CASCADE"), nullable=False, index=True
    )
    class_id: Mapped[int] = mapped_column(
        ForeignKey("classes.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    __table_args__ = (
        UniqueConstraint(
            "homework_id", "class_id", name="uq_homework_assignees_homework_class"
        ),
    )


class HomeworkSubmission(Base):
    __tablename__ = "homework_submissions"

    id: Mapped[int] = mapped_column(primary_key=True)
    homework_id: Mapped[int] = mapped_column(
        ForeignKey("homeworks.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    homework_question_id: Mapped[int] = mapped_column(
        ForeignKey("homework_questions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    attempt_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    answer: Mapped[object | None] = mapped_column(JSON, nullable=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    is_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    earned_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    judge_detail: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    __table_args__ = (
        CheckConstraint("kind IN ('RUN', 'SUBMIT')", name="ck_homework_submissions_kind"),
        CheckConstraint("attempt_no >= 1", name="ck_homework_submissions_attempt_no"),
        Index(
            "ix_homework_submissions_homework_user",
            "homework_id",
            "user_id",
        ),
    )

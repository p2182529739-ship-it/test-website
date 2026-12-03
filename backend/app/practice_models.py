"""Student practice sessions, solo submissions, stats, wrong-book, sets (P3 / P3.1 / P3.2)."""

from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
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


class PracticeSession(Base):
    """One student practice run drawn from the shared question bank."""

    __tablename__ = "practice_sessions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )

    tag_id: Mapped[int | None] = mapped_column(
        ForeignKey("tags.id", ondelete="SET NULL"), nullable=True
    )
    tag_path: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    stage_id: Mapped[int | None] = mapped_column(
        ForeignKey("learning_stages.id", ondelete="SET NULL"), nullable=True
    )
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("exam_categories.id", ondelete="SET NULL"), nullable=True
    )
    question_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    difficulty: Mapped[str | None] = mapped_column(String(20), nullable=True)
    from_wrong_book: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    time_limit_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)
    draft_answers: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    source_set_id: Mapped[int | None] = mapped_column(
        ForeignKey("practice_problem_sets.id", ondelete="SET NULL"), nullable=True
    )
    source_exam_id: Mapped[int | None] = mapped_column(
        ForeignKey("exams.id", ondelete="SET NULL"), nullable=True
    )

    feedback_mode: Mapped[str] = mapped_column(String(20), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="IN_PROGRESS"
    )

    requested_count: Mapped[int] = mapped_column(Integer, nullable=False)
    actual_count: Mapped[int] = mapped_column(Integer, nullable=False)
    correct_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    wrong_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    unanswered_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    duration_seconds: Mapped[int | None] = mapped_column(Integer, nullable=True)

    __table_args__ = (
        CheckConstraint(
            "feedback_mode IN ('IMMEDIATE', 'END')",
            name="ck_practice_sessions_feedback_mode",
        ),
        CheckConstraint(
            "status IN ('IN_PROGRESS', 'FINISHED')",
            name="ck_practice_sessions_status",
        ),
        CheckConstraint(
            "question_type IS NULL OR question_type IN ("
            "'SINGLE_CHOICE','MULTIPLE_CHOICE','TRUE_FALSE','FILL_BLANK','PROGRAMMING','SHORT_ANSWER')",
            name="ck_practice_sessions_question_type",
        ),
        CheckConstraint(
            "difficulty IS NULL OR difficulty IN ('EASY','MEDIUM','HARD')",
            name="ck_practice_sessions_difficulty",
        ),
        CheckConstraint(
            "requested_count > 0 AND actual_count > 0",
            name="ck_practice_sessions_counts_positive",
        ),
        CheckConstraint(
            "correct_count >= 0 AND wrong_count >= 0 AND unanswered_count >= 0",
            name="ck_practice_sessions_stats_nonneg",
        ),
        Index("ix_practice_sessions_user_id", "user_id"),
        Index("ix_practice_sessions_user_status", "user_id", "status"),
        Index("ix_practice_sessions_org_id", "org_id"),
        Index("ix_practice_sessions_source_exam_id", "source_exam_id"),
    )


class PracticeAnswer(Base):
    """One question slot inside a practice session."""

    __tablename__ = "practice_answers"

    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("practice_sessions.id", ondelete="CASCADE"), nullable=False
    )
    question_id: Mapped[int] = mapped_column(
        ForeignKey("questions.id", ondelete="RESTRICT"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    question_code: Mapped[str] = mapped_column(String(40), nullable=False)
    question_type: Mapped[str] = mapped_column(String(30), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    difficulty: Mapped[str] = mapped_column(String(20), nullable=False)
    expected_answer: Mapped[dict | list | str | bool | None] = mapped_column(
        JSON, nullable=True
    )
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)

    answer: Mapped[dict | list | str | int | float | bool | None] = mapped_column(
        JSON, nullable=True
    )
    is_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    judge_detail: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    is_submitted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    submitted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (
        UniqueConstraint(
            "session_id", "position", name="uq_practice_answers_session_position"
        ),
        UniqueConstraint(
            "session_id", "question_id", name="uq_practice_answers_session_question"
        ),
        CheckConstraint("position >= 1", name="ck_practice_answers_position"),
        Index("ix_practice_answers_session_id", "session_id"),
        Index("ix_practice_answers_question_id", "question_id"),
    )


class PracticeQuestionStat(Base):
    """Per-student aggregate status for a bank question (solo + session)."""

    __tablename__ = "practice_question_stats"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    question_id: Mapped[int] = mapped_column(
        ForeignKey("questions.id", ondelete="RESTRICT"), nullable=False
    )
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ATTEMPTED")
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    correct_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    wrong_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_result: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    last_practiced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (
        UniqueConstraint(
            "user_id", "question_id", name="uq_practice_question_stats_user_question"
        ),
        CheckConstraint(
            "status IN ('ATTEMPTED', 'SOLVED', 'MASTERED')",
            name="ck_practice_question_stats_status",
        ),
        Index("ix_practice_question_stats_user_id", "user_id"),
        Index("ix_practice_question_stats_question_id", "question_id"),
    )


class PracticeSubmission(Base):
    """One solo (or session-linked) run/submit record."""

    __tablename__ = "practice_submissions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    question_id: Mapped[int] = mapped_column(
        ForeignKey("questions.id", ondelete="RESTRICT"), nullable=False
    )
    session_id: Mapped[int | None] = mapped_column(
        ForeignKey("practice_sessions.id", ondelete="SET NULL"), nullable=True
    )
    language: Mapped[str | None] = mapped_column(String(40), nullable=True)
    answer: Mapped[dict | list | str | int | float | bool | None] = mapped_column(
        JSON, nullable=True
    )
    is_correct: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    judge_detail: Mapped[dict | list | None] = mapped_column(JSON, nullable=True)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        CheckConstraint("kind IN ('RUN', 'SUBMIT')", name="ck_practice_submissions_kind"),
        Index("ix_practice_submissions_user_id", "user_id"),
        Index("ix_practice_submissions_question_id", "question_id"),
        Index("ix_practice_submissions_user_question", "user_id", "question_id"),
    )


class PracticeWrongItem(Base):
    """Active wrong-book row; mastered_at set when removed/mastered."""

    __tablename__ = "practice_wrong_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    question_id: Mapped[int] = mapped_column(
        ForeignKey("questions.id", ondelete="RESTRICT"), nullable=False
    )
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    wrong_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    last_wrong_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    last_session_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    last_my_answer: Mapped[dict | list | str | int | float | bool | None] = mapped_column(
        JSON, nullable=True
    )
    mastered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (
        UniqueConstraint(
            "user_id", "question_id", name="uq_practice_wrong_items_user_question"
        ),
        Index("ix_practice_wrong_items_user_id", "user_id"),
        Index("ix_practice_wrong_items_user_mastered", "user_id", "mastered_at"),
    )


class PracticeFavorite(Base):
    """Student favorite of a bank question."""

    __tablename__ = "practice_favorites"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    question_id: Mapped[int] = mapped_column(
        ForeignKey("questions.id", ondelete="CASCADE"), nullable=False
    )
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        UniqueConstraint(
            "user_id", "question_id", name="uq_practice_favorites_user_question"
        ),
        Index("ix_practice_favorites_user_id", "user_id"),
    )


class PracticeNote(Base):
    """Per-student private note on a question."""

    __tablename__ = "practice_notes"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    question_id: Mapped[int] = mapped_column(
        ForeignKey("questions.id", ondelete="CASCADE"), nullable=False
    )
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        UniqueConstraint("user_id", "question_id", name="uq_practice_notes_user_question"),
        Index("ix_practice_notes_user_id", "user_id"),
    )


class PracticeProblemSet(Base):
    """Ordered problem set: student private or org-visible (admin)."""

    __tablename__ = "practice_problem_sets"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    owner_user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    visibility: Mapped[str] = mapped_column(String(20), nullable=False, default="PRIVATE")
    created_by_role: Mapped[str] = mapped_column(String(20), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        CheckConstraint(
            "visibility IN ('PRIVATE', 'ORG')",
            name="ck_practice_problem_sets_visibility",
        ),
        CheckConstraint(
            "created_by_role IN ('student', 'admin')",
            name="ck_practice_problem_sets_role",
        ),
        Index("ix_practice_problem_sets_org_id", "org_id"),
        Index("ix_practice_problem_sets_owner", "owner_user_id"),
    )


class PracticeProblemSetItem(Base):
    """Ordered question inside a problem set."""

    __tablename__ = "practice_problem_set_items"

    id: Mapped[int] = mapped_column(primary_key=True)
    set_id: Mapped[int] = mapped_column(
        ForeignKey("practice_problem_sets.id", ondelete="CASCADE"), nullable=False
    )
    question_id: Mapped[int] = mapped_column(
        ForeignKey("questions.id", ondelete="RESTRICT"), nullable=False
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False)

    __table_args__ = (
        UniqueConstraint("set_id", "position", name="uq_practice_set_items_set_position"),
        UniqueConstraint("set_id", "question_id", name="uq_practice_set_items_set_question"),
        CheckConstraint("position >= 1", name="ck_practice_set_items_position"),
        Index("ix_practice_set_items_set_id", "set_id"),
    )


class PracticeProblemSetProgress(Base):
    """Per-student progress on a problem set."""

    __tablename__ = "practice_problem_set_progress"

    id: Mapped[int] = mapped_column(primary_key=True)
    set_id: Mapped[int] = mapped_column(
        ForeignKey("practice_problem_sets.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    solved_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        UniqueConstraint("set_id", "user_id", name="uq_practice_set_progress_set_user"),
        Index("ix_practice_set_progress_user_id", "user_id"),
    )


class PracticeDailyChallenge(Base):
    """Org-scoped daily practice question."""

    __tablename__ = "practice_daily_challenges"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    challenge_date: Mapped[date] = mapped_column(Date, nullable=False)
    question_id: Mapped[int] = mapped_column(
        ForeignKey("questions.id", ondelete="RESTRICT"), nullable=False
    )
    created_by: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        UniqueConstraint(
            "org_id", "challenge_date", name="uq_practice_daily_org_date"
        ),
        Index("ix_practice_daily_org_date", "org_id", "challenge_date"),
    )


class PracticeDailyCompletion(Base):
    """Student marked or auto-completed a daily challenge day."""

    __tablename__ = "practice_daily_completions"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    org_id: Mapped[int] = mapped_column(
        ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False
    )
    challenge_date: Mapped[date] = mapped_column(Date, nullable=False)
    completed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    __table_args__ = (
        UniqueConstraint(
            "user_id", "challenge_date", name="uq_practice_daily_completion_user_date"
        ),
        Index("ix_practice_daily_completion_user", "user_id"),
    )

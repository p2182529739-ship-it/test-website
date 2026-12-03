"""PTA: homework entity, focus_leave_limit, behavior events, exam broadcasts."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261202_0051"
down_revision = "20261127_0050"
branch_labels = None
depends_on = None


def _json_type():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        return postgresql.JSONB(astext_type=sa.Text())
    return sa.JSON()


def upgrade() -> None:
    json_type = _json_type()

    op.add_column(
        "exams",
        sa.Column("focus_leave_limit", sa.Integer(), nullable=True),
    )

    op.create_table(
        "exam_behavior_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "attempt_id",
            sa.Integer(),
            sa.ForeignKey("exam_attempts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "exam_id",
            sa.Integer(),
            sa.ForeignKey("exams.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("payload", json_type, nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index("ix_exam_behavior_events_attempt_id", "exam_behavior_events", ["attempt_id"])
    op.create_index("ix_exam_behavior_events_exam_id", "exam_behavior_events", ["exam_id"])

    op.create_table(
        "exam_broadcasts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "exam_id",
            sa.Integer(),
            sa.ForeignKey("exams.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "created_by",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index("ix_exam_broadcasts_exam_id", "exam_broadcasts", ["exam_id"])

    op.create_table(
        "homeworks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("due_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "allow_late",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column(
            "max_submissions",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default=sa.text("'DRAFT'"),
        ),
        sa.Column(
            "created_by",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint(
            "status IN ('DRAFT', 'PUBLISHED', 'CLOSED')",
            name="ck_homeworks_status",
        ),
        sa.CheckConstraint(
            "max_submissions >= 0",
            name="ck_homeworks_max_submissions",
        ),
    )
    op.create_index("ix_homeworks_org_id", "homeworks", ["org_id"])
    op.create_index("ix_homeworks_status", "homeworks", ["status"])

    op.create_table(
        "homework_questions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "homework_id",
            sa.Integer(),
            sa.ForeignKey("homeworks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "question_id",
            sa.Integer(),
            sa.ForeignKey("questions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False, server_default=sa.text("10")),
        sa.Column("question_snapshot", json_type, nullable=True),
        sa.UniqueConstraint(
            "homework_id",
            "position",
            name="uq_homework_questions_homework_position",
        ),
        sa.UniqueConstraint(
            "homework_id",
            "question_id",
            name="uq_homework_questions_homework_question",
        ),
        sa.CheckConstraint("position >= 1", name="ck_homework_questions_position"),
        sa.CheckConstraint("score >= 0", name="ck_homework_questions_score"),
    )
    op.create_index("ix_homework_questions_homework_id", "homework_questions", ["homework_id"])

    op.create_table(
        "homework_assignees",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "homework_id",
            sa.Integer(),
            sa.ForeignKey("homeworks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "class_id",
            sa.Integer(),
            sa.ForeignKey("classes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.UniqueConstraint(
            "homework_id",
            "class_id",
            name="uq_homework_assignees_homework_class",
        ),
    )
    op.create_index("ix_homework_assignees_homework_id", "homework_assignees", ["homework_id"])

    op.create_table(
        "homework_submissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "homework_id",
            sa.Integer(),
            sa.ForeignKey("homeworks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "homework_question_id",
            sa.Integer(),
            sa.ForeignKey("homework_questions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("attempt_no", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column("answer", json_type, nullable=True),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("is_correct", sa.Boolean(), nullable=True),
        sa.Column("earned_score", sa.Integer(), nullable=True),
        sa.Column("judge_detail", json_type, nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint(
            "kind IN ('RUN', 'SUBMIT')",
            name="ck_homework_submissions_kind",
        ),
        sa.CheckConstraint(
            "attempt_no >= 1",
            name="ck_homework_submissions_attempt_no",
        ),
    )
    op.create_index(
        "ix_homework_submissions_homework_user",
        "homework_submissions",
        ["homework_id", "user_id"],
    )
    op.create_index(
        "ix_homework_submissions_hq",
        "homework_submissions",
        ["homework_question_id"],
    )


def downgrade() -> None:
    op.drop_table("homework_submissions")
    op.drop_table("homework_assignees")
    op.drop_table("homework_questions")
    op.drop_table("homeworks")
    op.drop_table("exam_broadcasts")
    op.drop_table("exam_behavior_events")
    op.drop_column("exams", "focus_leave_limit")

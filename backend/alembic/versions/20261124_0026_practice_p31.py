"""P3.1 practice: solo stats/submissions/wrong items + session filter fields."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261124_0026"
down_revision = "20261124_0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")

    op.add_column(
        "practice_sessions",
        sa.Column(
            "stage_id",
            sa.Integer(),
            sa.ForeignKey("learning_stages.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "practice_sessions",
        sa.Column(
            "category_id",
            sa.Integer(),
            sa.ForeignKey("exam_categories.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "practice_sessions",
        sa.Column(
            "from_wrong_book",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "practice_sessions",
        sa.Column("time_limit_seconds", sa.Integer(), nullable=True),
    )
    op.add_column(
        "practice_sessions",
        sa.Column("draft_answers", json_type, nullable=True),
    )

    op.create_table(
        "practice_question_stats",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "question_id",
            sa.Integer(),
            sa.ForeignKey("questions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="ATTEMPTED"),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("correct_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("wrong_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_result", sa.Boolean(), nullable=True),
        sa.Column("last_practiced_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('ATTEMPTED', 'SOLVED', 'MASTERED')",
            name="ck_practice_question_stats_status",
        ),
        sa.UniqueConstraint("user_id", "question_id", name="uq_practice_question_stats_user_question"),
    )
    op.create_index("ix_practice_question_stats_user_id", "practice_question_stats", ["user_id"])
    op.create_index(
        "ix_practice_question_stats_question_id", "practice_question_stats", ["question_id"]
    )

    op.create_table(
        "practice_submissions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "question_id",
            sa.Integer(),
            sa.ForeignKey("questions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "session_id",
            sa.Integer(),
            sa.ForeignKey("practice_sessions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("language", sa.String(length=40), nullable=True),
        sa.Column("answer", json_type, nullable=True),
        sa.Column("is_correct", sa.Boolean(), nullable=True),
        sa.Column("judge_detail", json_type, nullable=True),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("kind IN ('RUN', 'SUBMIT')", name="ck_practice_submissions_kind"),
    )
    op.create_index("ix_practice_submissions_user_id", "practice_submissions", ["user_id"])
    op.create_index("ix_practice_submissions_question_id", "practice_submissions", ["question_id"])
    op.create_index(
        "ix_practice_submissions_user_question",
        "practice_submissions",
        ["user_id", "question_id"],
    )

    op.create_table(
        "practice_wrong_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "question_id",
            sa.Integer(),
            sa.ForeignKey("questions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("wrong_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("last_wrong_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_session_id", sa.Integer(), nullable=True),
        sa.Column("last_my_answer", json_type, nullable=True),
        sa.Column("mastered_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("user_id", "question_id", name="uq_practice_wrong_items_user_question"),
    )
    op.create_index("ix_practice_wrong_items_user_id", "practice_wrong_items", ["user_id"])
    op.create_index(
        "ix_practice_wrong_items_user_mastered",
        "practice_wrong_items",
        ["user_id", "mastered_at"],
    )

    # Backfill wrong items from historical session answers.
    op.execute(
        """
        INSERT INTO practice_wrong_items (
            user_id, question_id, org_id, wrong_count, last_wrong_at,
            last_session_id, last_my_answer, mastered_at
        )
        SELECT
            s.user_id,
            a.question_id,
            s.org_id,
            COUNT(*)::int,
            MAX(COALESCE(a.submitted_at, s.finished_at, s.started_at)),
            (
                SELECT a2.session_id
                FROM practice_answers a2
                JOIN practice_sessions s2 ON s2.id = a2.session_id
                WHERE s2.user_id = s.user_id
                  AND a2.question_id = a.question_id
                  AND a2.is_correct IS FALSE
                ORDER BY COALESCE(a2.submitted_at, s2.started_at) DESC, a2.id DESC
                LIMIT 1
            ),
            (
                SELECT a3.answer
                FROM practice_answers a3
                JOIN practice_sessions s3 ON s3.id = a3.session_id
                WHERE s3.user_id = s.user_id
                  AND a3.question_id = a.question_id
                  AND a3.is_correct IS FALSE
                ORDER BY COALESCE(a3.submitted_at, s3.started_at) DESC, a3.id DESC
                LIMIT 1
            ),
            NULL
        FROM practice_answers a
        JOIN practice_sessions s ON s.id = a.session_id
        WHERE a.is_correct IS FALSE
        GROUP BY s.user_id, a.question_id, s.org_id
        ON CONFLICT (user_id, question_id) DO NOTHING
        """
    )

    # Backfill question stats from submitted practice answers.
    op.execute(
        """
        INSERT INTO practice_question_stats (
            user_id, question_id, org_id, status,
            attempt_count, correct_count, wrong_count,
            last_result, last_practiced_at
        )
        SELECT
            s.user_id,
            a.question_id,
            s.org_id,
            CASE
                WHEN BOOL_OR(a.is_correct IS TRUE) THEN 'SOLVED'
                ELSE 'ATTEMPTED'
            END,
            COUNT(*) FILTER (WHERE a.is_submitted IS TRUE)::int,
            COUNT(*) FILTER (WHERE a.is_correct IS TRUE)::int,
            COUNT(*) FILTER (WHERE a.is_correct IS FALSE)::int,
            (
                SELECT a4.is_correct
                FROM practice_answers a4
                JOIN practice_sessions s4 ON s4.id = a4.session_id
                WHERE s4.user_id = s.user_id
                  AND a4.question_id = a.question_id
                  AND a4.is_submitted IS TRUE
                ORDER BY COALESCE(a4.submitted_at, s4.started_at) DESC, a4.id DESC
                LIMIT 1
            ),
            MAX(COALESCE(a.submitted_at, s.finished_at, s.started_at))
        FROM practice_answers a
        JOIN practice_sessions s ON s.id = a.session_id
        WHERE a.is_submitted IS TRUE
        GROUP BY s.user_id, a.question_id, s.org_id
        ON CONFLICT (user_id, question_id) DO NOTHING
        """
    )


def downgrade() -> None:
    op.drop_index("ix_practice_wrong_items_user_mastered", table_name="practice_wrong_items")
    op.drop_index("ix_practice_wrong_items_user_id", table_name="practice_wrong_items")
    op.drop_table("practice_wrong_items")
    op.drop_index("ix_practice_submissions_user_question", table_name="practice_submissions")
    op.drop_index("ix_practice_submissions_question_id", table_name="practice_submissions")
    op.drop_index("ix_practice_submissions_user_id", table_name="practice_submissions")
    op.drop_table("practice_submissions")
    op.drop_index("ix_practice_question_stats_question_id", table_name="practice_question_stats")
    op.drop_index("ix_practice_question_stats_user_id", table_name="practice_question_stats")
    op.drop_table("practice_question_stats")
    op.drop_column("practice_sessions", "draft_answers")
    op.drop_column("practice_sessions", "time_limit_seconds")
    op.drop_column("practice_sessions", "from_wrong_book")
    op.drop_column("practice_sessions", "category_id")
    op.drop_column("practice_sessions", "stage_id")

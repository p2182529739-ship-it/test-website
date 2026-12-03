"""P3: student practice sessions and answers."""

from alembic import op
import sqlalchemy as sa

revision = "20261114_0010"
down_revision = "20261113_0009"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "practice_sessions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "tag_id",
            sa.Integer(),
            sa.ForeignKey("tags.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("tag_path", sa.String(1000), nullable=True),
        sa.Column("question_type", sa.String(30), nullable=True),
        sa.Column("difficulty", sa.String(20), nullable=True),
        sa.Column("feedback_mode", sa.String(20), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="IN_PROGRESS"),
        sa.Column("requested_count", sa.Integer(), nullable=False),
        sa.Column("actual_count", sa.Integer(), nullable=False),
        sa.Column("correct_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("wrong_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("unanswered_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("duration_seconds", sa.Integer(), nullable=True),
        sa.CheckConstraint(
            "feedback_mode IN ('IMMEDIATE', 'END')",
            name="ck_practice_sessions_feedback_mode",
        ),
        sa.CheckConstraint(
            "status IN ('IN_PROGRESS', 'FINISHED')",
            name="ck_practice_sessions_status",
        ),
        sa.CheckConstraint(
            "question_type IS NULL OR question_type IN ("
            "'SINGLE_CHOICE','MULTIPLE_CHOICE','TRUE_FALSE','FILL_BLANK','PROGRAMMING')",
            name="ck_practice_sessions_question_type",
        ),
        sa.CheckConstraint(
            "difficulty IS NULL OR difficulty IN ('EASY','MEDIUM','HARD')",
            name="ck_practice_sessions_difficulty",
        ),
        sa.CheckConstraint(
            "requested_count > 0 AND actual_count > 0",
            name="ck_practice_sessions_counts_positive",
        ),
        sa.CheckConstraint(
            "correct_count >= 0 AND wrong_count >= 0 AND unanswered_count >= 0",
            name="ck_practice_sessions_stats_nonneg",
        ),
    )
    op.create_index("ix_practice_sessions_user_id", "practice_sessions", ["user_id"])
    op.create_index(
        "ix_practice_sessions_user_status", "practice_sessions", ["user_id", "status"]
    )
    op.create_index("ix_practice_sessions_org_id", "practice_sessions", ["org_id"])

    op.create_table(
        "practice_answers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "session_id",
            sa.Integer(),
            sa.ForeignKey("practice_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "question_id",
            sa.Integer(),
            sa.ForeignKey("questions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("question_code", sa.String(40), nullable=False),
        sa.Column("question_type", sa.String(30), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("difficulty", sa.String(20), nullable=False),
        sa.Column("expected_answer", sa.JSON(), nullable=True),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("answer", sa.JSON(), nullable=True),
        sa.Column("is_correct", sa.Boolean(), nullable=True),
        sa.Column("is_submitted", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint(
            "session_id", "position", name="uq_practice_answers_session_position"
        ),
        sa.UniqueConstraint(
            "session_id", "question_id", name="uq_practice_answers_session_question"
        ),
        sa.CheckConstraint("position >= 1", name="ck_practice_answers_position"),
    )
    op.create_index("ix_practice_answers_session_id", "practice_answers", ["session_id"])
    op.create_index(
        "ix_practice_answers_question_id", "practice_answers", ["question_id"]
    )
    op.create_index(
        "ix_practice_answers_wrong",
        "practice_answers",
        ["question_id"],
        postgresql_where=sa.text("is_correct IS FALSE"),
    )


def downgrade():
    op.drop_index("ix_practice_answers_wrong", table_name="practice_answers")
    op.drop_index("ix_practice_answers_question_id", table_name="practice_answers")
    op.drop_index("ix_practice_answers_session_id", table_name="practice_answers")
    op.drop_table("practice_answers")
    op.drop_index("ix_practice_sessions_org_id", table_name="practice_sessions")
    op.drop_index("ix_practice_sessions_user_status", table_name="practice_sessions")
    op.drop_index("ix_practice_sessions_user_id", table_name="practice_sessions")
    op.drop_table("practice_sessions")

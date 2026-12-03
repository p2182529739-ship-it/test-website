"""P4: short-answer questions, media assets, score export jobs, exam archive."""

from alembic import op
import sqlalchemy as sa

revision = "20261114_0011"
down_revision = "20261114_0010"
branch_labels = None
depends_on = None

QUESTION_TYPES = (
    "SINGLE_CHOICE",
    "MULTIPLE_CHOICE",
    "TRUE_FALSE",
    "FILL_BLANK",
    "PROGRAMMING",
    "SHORT_ANSWER",
)


def upgrade():
    op.drop_constraint("ck_questions_type", "questions", type_="check")
    op.create_check_constraint(
        "ck_questions_type",
        "questions",
        "type IN (" + ",".join(f"'{item}'" for item in QUESTION_TYPES) + ")",
    )
    op.add_column("questions", sa.Column("qa_rubrics", sa.JSON(), nullable=True))

    op.create_table(
        "question_assets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "question_id",
            sa.Integer(),
            sa.ForeignKey("questions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("storage_key", sa.String(128), nullable=False, unique=True),
        sa.Column("original_name", sa.String(255), nullable=False),
        sa.Column("content_type", sa.String(100), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("size_bytes > 0", name="ck_question_assets_size"),
    )
    op.create_index("ix_question_assets_question_id", "question_assets", ["question_id"])
    op.create_index("ix_question_assets_org_id", "question_assets", ["org_id"])

    op.add_column("exam_question_snapshots", sa.Column("qa_rubrics", sa.JSON(), nullable=True))

    op.add_column("attempt_answers", sa.Column("grader_comment", sa.Text(), nullable=True))
    op.add_column(
        "attempt_answers",
        sa.Column("graded_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
    )
    op.add_column("attempt_answers", sa.Column("graded_at", sa.DateTime(timezone=True), nullable=True))

    op.add_column("exams", sa.Column("archived_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "exams",
        sa.Column("archive_status", sa.String(20), nullable=False, server_default="ACTIVE"),
    )
    op.add_column(
        "exams",
        sa.Column("student_paper_visible", sa.Boolean(), nullable=False, server_default=sa.text("true")),
    )
    op.create_check_constraint(
        "ck_exams_archive_status",
        "exams",
        "archive_status IN ('ACTIVE', 'ARCHIVED')",
    )
    op.create_index("ix_exams_archive_status", "exams", ["archive_status"])

    op.create_table(
        "score_export_jobs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exam_id", sa.Integer(), sa.ForeignKey("exams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("format", sa.String(10), nullable=False),
        sa.Column("class_id", sa.Integer(), sa.ForeignKey("classes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="READY"),
        sa.Column("file_name", sa.String(255), nullable=False),
        sa.Column("storage_key", sa.String(128), nullable=False, unique=True),
        sa.Column("row_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("format IN ('xlsx', 'csv')", name="ck_score_export_jobs_format"),
        sa.CheckConstraint("status IN ('PENDING', 'READY', 'FAILED')", name="ck_score_export_jobs_status"),
    )
    op.create_index("ix_score_export_jobs_exam_id", "score_export_jobs", ["exam_id"])

    op.drop_constraint("ck_practice_sessions_question_type", "practice_sessions", type_="check")
    op.create_check_constraint(
        "ck_practice_sessions_question_type",
        "practice_sessions",
        "question_type IS NULL OR question_type IN ("
        + ",".join(f"'{item}'" for item in QUESTION_TYPES)
        + ")",
    )


def downgrade():
    op.drop_constraint("ck_practice_sessions_question_type", "practice_sessions", type_="check")
    op.create_check_constraint(
        "ck_practice_sessions_question_type",
        "practice_sessions",
        "question_type IS NULL OR question_type IN ("
        "'SINGLE_CHOICE','MULTIPLE_CHOICE','TRUE_FALSE','FILL_BLANK','PROGRAMMING')",
    )
    op.drop_index("ix_score_export_jobs_exam_id", table_name="score_export_jobs")
    op.drop_table("score_export_jobs")
    op.drop_index("ix_exams_archive_status", table_name="exams")
    op.drop_constraint("ck_exams_archive_status", "exams", type_="check")
    op.drop_column("exams", "student_paper_visible")
    op.drop_column("exams", "archive_status")
    op.drop_column("exams", "archived_at")
    op.drop_column("attempt_answers", "graded_at")
    op.drop_column("attempt_answers", "graded_by")
    op.drop_column("attempt_answers", "grader_comment")
    op.drop_column("exam_question_snapshots", "qa_rubrics")
    op.drop_index("ix_question_assets_org_id", table_name="question_assets")
    op.drop_index("ix_question_assets_question_id", table_name="question_assets")
    op.drop_table("question_assets")
    op.drop_column("questions", "qa_rubrics")
    op.drop_constraint("ck_questions_type", "questions", type_="check")
    op.create_check_constraint(
        "ck_questions_type",
        "questions",
        "type IN ('SINGLE_CHOICE','MULTIPLE_CHOICE','TRUE_FALSE','FILL_BLANK','PROGRAMMING')",
    )

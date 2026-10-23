"""Add question bank tables without changing users."""
from alembic import op
import sqlalchemy as sa
revision = "0002_question_bank"
down_revision = "0001_existing_users"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("questions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("question_code", sa.String(40), nullable=False, unique=True),
        sa.Column("type", sa.String(30), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("difficulty", sa.String(20), nullable=False),
        sa.Column("answer", sa.JSON(), nullable=True),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("type IN ('SINGLE_CHOICE','MULTIPLE_CHOICE','TRUE_FALSE','FILL_BLANK','PROGRAMMING')", name="ck_questions_type"),
        sa.CheckConstraint("difficulty IN ('EASY','MEDIUM','HARD')", name="ck_questions_difficulty"),
    )
    op.create_index("ix_questions_type_difficulty", "questions", ["type", "difficulty"])
    op.create_table("tags",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False, unique=True),
        sa.Column("category", sa.String(100), nullable=True),
    )
    op.create_table("question_tags",
        sa.Column("question_id", sa.Integer(), sa.ForeignKey("questions.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("tag_id", sa.Integer(), sa.ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
    )
    op.create_table("programming_problems",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("question_id", sa.Integer(), sa.ForeignKey("questions.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("allowed_languages", sa.JSON(), nullable=False),
        sa.Column("time_limit_ms", sa.Integer(), nullable=False),
        sa.Column("memory_limit_kb", sa.Integer(), nullable=False),
        sa.CheckConstraint("time_limit_ms > 0", name="ck_programming_time_positive"),
        sa.CheckConstraint("memory_limit_kb > 0", name="ck_programming_memory_positive"),
    )
    op.create_table("test_cases",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("programming_problem_id", sa.Integer(), sa.ForeignKey("programming_problems.id", ondelete="CASCADE"), nullable=False),
        sa.Column("input_data", sa.Text(), nullable=False),
        sa.Column("expected_output", sa.Text(), nullable=False),
        sa.Column("is_public", sa.Boolean(), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.CheckConstraint("score >= 0", name="ck_test_cases_score_nonnegative"),
    )
    op.create_index("ix_test_cases_programming_problem_id", "test_cases", ["programming_problem_id"])

def downgrade():
    op.drop_index("ix_test_cases_programming_problem_id", table_name="test_cases")
    op.drop_table("test_cases")
    op.drop_table("programming_problems")
    op.drop_table("question_tags")
    op.drop_table("tags")
    op.drop_index("ix_questions_type_difficulty", table_name="questions")
    op.drop_table("questions")

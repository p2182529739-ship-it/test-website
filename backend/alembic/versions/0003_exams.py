"""Add exams and exam_questions tables; preserve all existing data."""
from alembic import op
import sqlalchemy as sa

revision = "0003_exams"
down_revision = "0002_question_bank"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("exams",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("duration_minutes", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("duration_minutes > 0", name="ck_exams_duration_positive"),
        sa.CheckConstraint("status IN ('DRAFT', 'PUBLISHED')", name="ck_exams_status"),
    )
    op.create_index("ix_exams_status", "exams", ["status"])
    op.create_table("exam_questions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exam_id", sa.Integer(), sa.ForeignKey("exams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("question_id", sa.Integer(), sa.ForeignKey("questions.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.CheckConstraint("position > 0", name="ck_exam_questions_position_positive"),
        sa.CheckConstraint("score > 0", name="ck_exam_questions_score_positive"),
        sa.UniqueConstraint("exam_id", "question_id", name="uq_exam_questions_exam_question"),
        sa.UniqueConstraint("exam_id", "position", name="uq_exam_questions_exam_position"),
    )
    op.create_index("ix_exam_questions_exam_id", "exam_questions", ["exam_id"])

def downgrade():
    op.drop_index("ix_exam_questions_exam_id", table_name="exam_questions")
    op.drop_table("exam_questions")
    op.drop_index("ix_exams_status", table_name="exams")
    op.drop_table("exams")

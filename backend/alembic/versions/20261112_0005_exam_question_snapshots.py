"""Store immutable question content for published exams."""
from alembic import op
import sqlalchemy as sa

revision = "20261112_0005"
down_revision = "20261112_0004"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "exam_question_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exam_question_id", sa.Integer(), sa.ForeignKey("exam_questions.id", ondelete="CASCADE"), nullable=False, unique=True),
        sa.Column("question_code", sa.String(40), nullable=False),
        sa.Column("type", sa.String(30), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("difficulty", sa.String(20), nullable=False),
        sa.Column("answer", sa.JSON(), nullable=True),
        sa.Column("explanation", sa.Text(), nullable=True),
        sa.Column("programming", sa.JSON(), nullable=True),
    )
    op.execute("""
        INSERT INTO exam_question_snapshots
            (exam_question_id, question_code, type, title, content, difficulty, answer, explanation, programming)
        SELECT eq.id, q.question_code, q.type, q.title, q.content, q.difficulty, q.answer, q.explanation,
            CASE WHEN pp.id IS NULL THEN NULL ELSE json_build_object(
                'allowed_languages', pp.allowed_languages,
                'time_limit_ms', pp.time_limit_ms,
                'memory_limit_kb', pp.memory_limit_kb,
                'test_cases', COALESCE((
                    SELECT json_agg(json_build_object(
                        'input_data', tc.input_data,
                        'expected_output', tc.expected_output,
                        'is_public', tc.is_public,
                        'score', tc.score
                    ) ORDER BY tc.id)
                    FROM test_cases tc WHERE tc.programming_problem_id = pp.id
                ), '[]'::json)
            ) END
        FROM exam_questions eq JOIN questions q ON q.id = eq.question_id
        JOIN exams e ON e.id = eq.exam_id
        LEFT JOIN programming_problems pp ON pp.question_id = q.id
        WHERE e.status = 'PUBLISHED'
    """)


def downgrade():
    op.drop_table("exam_question_snapshots")

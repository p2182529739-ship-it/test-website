"""Store auditable random paper generation records."""
from alembic import op
import sqlalchemy as sa

revision = "20261112_0006"
down_revision = "20261112_0005"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "paper_generations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exam_id", sa.Integer(), sa.ForeignKey("exams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("seed", sa.Integer(), nullable=False),
        sa.Column("rules", sa.JSON(), nullable=False),
        sa.Column("tag_ids", sa.JSON(), nullable=False),
        sa.Column("tag_match", sa.String(10), nullable=False),
        sa.Column("generated_question_ids", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_paper_generations_exam_id", "paper_generations", ["exam_id"])


def downgrade():
    op.drop_index("ix_paper_generations_exam_id", table_name="paper_generations")
    op.drop_table("paper_generations")

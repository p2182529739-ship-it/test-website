"""Add judge_detail JSON for programming auto-grading results."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261117_0018"
down_revision = "20261117_0017"
branch_labels = None
depends_on = None


def upgrade():
    json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
    op.add_column("attempt_answers", sa.Column("judge_detail", json_type, nullable=True))
    op.add_column("practice_answers", sa.Column("judge_detail", json_type, nullable=True))


def downgrade():
    op.drop_column("practice_answers", "judge_detail")
    op.drop_column("attempt_answers", "judge_detail")

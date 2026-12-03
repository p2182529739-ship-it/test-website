"""Store question image binaries in the database (not only a local path)."""

from alembic import op
import sqlalchemy as sa

revision = "20261114_0012"
down_revision = "20261114_0011"
branch_labels = None
depends_on = None


def upgrade():
    # Binary payload travels with the database so API and browser need not share a disk.
    op.add_column("question_assets", sa.Column("data", sa.LargeBinary(), nullable=True))


def downgrade():
    op.drop_column("question_assets", "data")

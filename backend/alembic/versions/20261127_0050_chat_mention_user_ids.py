"""Store per-user @mentions on chat messages."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "20261127_0050"
down_revision = "20261127_0049"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        col_type = postgresql.JSONB(astext_type=sa.Text())
    else:
        col_type = sa.JSON()
    op.add_column(
        "chat_messages",
        sa.Column("mention_user_ids", col_type, nullable=True),
    )


def downgrade() -> None:
    op.drop_column("chat_messages", "mention_user_ids")

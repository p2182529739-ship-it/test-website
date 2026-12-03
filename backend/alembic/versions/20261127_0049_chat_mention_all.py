"""Add chat_messages.mention_all for @所有人 notifications."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261127_0049"
down_revision = "20261127_0048"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "chat_messages",
        sa.Column(
            "mention_all",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )


def downgrade() -> None:
    op.drop_column("chat_messages", "mention_all")

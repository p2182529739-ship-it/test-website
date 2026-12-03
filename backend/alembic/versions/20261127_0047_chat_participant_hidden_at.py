"""Add chat_participants.hidden_at for unilateral hide-from-list."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261127_0047"
down_revision = "20261126_0046"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "chat_participants",
        sa.Column("hidden_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("chat_participants", "hidden_at")

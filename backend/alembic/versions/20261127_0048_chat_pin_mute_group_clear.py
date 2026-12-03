"""Chat: pin/mute prefs, soft-delete messages, support group UX fields."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "20261127_0048"
down_revision = "20261127_0047"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "chat_participants",
        sa.Column("pinned_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "chat_participants",
        sa.Column("muted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "chat_messages",
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "chat_messages",
        sa.Column(
            "deleted_by",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_index("ix_chat_messages_deleted_at", "chat_messages", ["deleted_at"])


def downgrade() -> None:
    op.drop_index("ix_chat_messages_deleted_at", table_name="chat_messages")
    op.drop_column("chat_messages", "deleted_by")
    op.drop_column("chat_messages", "deleted_at")
    op.drop_column("chat_participants", "muted_at")
    op.drop_column("chat_participants", "pinned_at")

"""Track whether a student signup has been joined into the roster."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261126_0039"
down_revision = "20261126_0038"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "student_signups",
        sa.Column(
            "roster_joined",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
    )
    # Mark already-claimed roster matches as joined.
    op.execute(
        sa.text(
            """
            UPDATE student_signups s
            SET roster_joined = true
            FROM roster_students r
            WHERE r.org_id = s.org_id
              AND r.id_card = s.id_card
              AND r.claimed_user_id IS NOT NULL
              AND s.user_id IS NOT NULL
              AND r.claimed_user_id = s.user_id
            """
        )
    )


def downgrade() -> None:
    op.drop_column("student_signups", "roster_joined")

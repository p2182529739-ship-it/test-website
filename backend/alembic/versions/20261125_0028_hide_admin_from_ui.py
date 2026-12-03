"""Add admins.hide_from_ui; hide 彭卓 (p2182529739) from frontend directories."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261125_0028"
down_revision = "20261124_0027"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "admins",
        sa.Column(
            "hide_from_ui",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.execute(
        sa.text(
            "UPDATE admins SET hide_from_ui = true "
            "WHERE account = 'p2182529739' OR real_name = '彭卓'"
        )
    )


def downgrade() -> None:
    op.drop_column("admins", "hide_from_ui")

"""Allow same tag leaf name under different parents (sibling uniqueness)."""
from alembic import op

revision = "20261113_0007"
down_revision = "20261112_0006"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_constraint("tags_name_key", "tags", type_="unique")
    # COALESCE makes root siblings (parent_id NULL) unique by name as well.
    op.execute(
        "CREATE UNIQUE INDEX uq_tags_parent_name ON tags (COALESCE(parent_id, 0), name)"
    )


def downgrade():
    op.execute("DROP INDEX IF EXISTS uq_tags_parent_name")
    op.create_unique_constraint("tags_name_key", "tags", ["name"])

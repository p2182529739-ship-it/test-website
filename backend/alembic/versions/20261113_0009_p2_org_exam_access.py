"""P2: organizations, classes, exam schedule, participants and access channels."""
from alembic import op
import sqlalchemy as sa

revision = "20261113_0009"
down_revision = "20261113_0008"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "organizations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(255), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.execute(
        "INSERT INTO organizations (id, name, created_at) "
        "VALUES (1, '默认组织', NOW())"
    )

    op.add_column("users", sa.Column("org_id", sa.Integer(), nullable=True))
    op.create_foreign_key("fk_users_org_id", "users", "organizations", ["org_id"], ["id"], ondelete="RESTRICT")
    op.execute("UPDATE users SET org_id = 1 WHERE org_id IS NULL")
    op.alter_column("users", "org_id", nullable=False)
    op.create_index("ix_users_org_id", "users", ["org_id"])

    op.create_table(
        "classes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("org_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("org_id", "name", name="uq_classes_org_name"),
    )
    op.create_index("ix_classes_org_id", "classes", ["org_id"])

    op.create_table(
        "class_members",
        sa.Column("class_id", sa.Integer(), sa.ForeignKey("classes.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.add_column("exams", sa.Column("org_id", sa.Integer(), nullable=True))
    op.create_foreign_key("fk_exams_org_id", "exams", "organizations", ["org_id"], ["id"], ondelete="RESTRICT")
    op.execute("UPDATE exams SET org_id = 1 WHERE org_id IS NULL")
    op.alter_column("exams", "org_id", nullable=False)
    op.create_index("ix_exams_org_id", "exams", ["org_id"])
    op.add_column("exams", sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("exams", sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True))

    op.create_table(
        "exam_assignees",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exam_id", sa.Integer(), sa.ForeignKey("exams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=True),
        sa.Column("class_id", sa.Integer(), sa.ForeignKey("classes.id", ondelete="CASCADE"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(user_id IS NOT NULL AND class_id IS NULL) OR (user_id IS NULL AND class_id IS NOT NULL)",
            name="ck_exam_assignees_xor",
        ),
    )
    op.create_index("ix_exam_assignees_exam_id", "exam_assignees", ["exam_id"])
    op.create_index("uq_exam_assignees_exam_user", "exam_assignees", ["exam_id", "user_id"], unique=True, postgresql_where=sa.text("user_id IS NOT NULL"))
    op.create_index("uq_exam_assignees_exam_class", "exam_assignees", ["exam_id", "class_id"], unique=True, postgresql_where=sa.text("class_id IS NOT NULL"))

    op.create_table(
        "exam_participants",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exam_id", sa.Integer(), sa.ForeignKey("exams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("class_id", sa.Integer(), sa.ForeignKey("classes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("exam_id", "user_id", name="uq_exam_participants_exam_user"),
    )
    op.create_index("ix_exam_participants_exam_id", "exam_participants", ["exam_id"])

    op.create_table(
        "exam_access_channels",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("exam_id", sa.Integer(), sa.ForeignKey("exams.id", ondelete="CASCADE"), nullable=False),
        sa.Column("class_id", sa.Integer(), sa.ForeignKey("classes.id", ondelete="SET NULL"), nullable=True),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("exam_code", sa.String(32), nullable=False, unique=True),
        sa.Column("token_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("token_hint", sa.String(8), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_exam_access_channels_exam_id", "exam_access_channels", ["exam_id"])


def downgrade():
    op.drop_table("exam_access_channels")
    op.drop_table("exam_participants")
    op.drop_index("uq_exam_assignees_exam_class", table_name="exam_assignees")
    op.drop_index("uq_exam_assignees_exam_user", table_name="exam_assignees")
    op.drop_table("exam_assignees")
    op.drop_column("exams", "ends_at")
    op.drop_column("exams", "starts_at")
    op.drop_index("ix_exams_org_id", table_name="exams")
    op.drop_constraint("fk_exams_org_id", "exams", type_="foreignkey")
    op.drop_column("exams", "org_id")
    op.drop_table("class_members")
    op.drop_table("classes")
    op.drop_index("ix_users_org_id", table_name="users")
    op.drop_constraint("fk_users_org_id", "users", type_="foreignkey")
    op.drop_column("users", "org_id")
    op.drop_table("organizations")

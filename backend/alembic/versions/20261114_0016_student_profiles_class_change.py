"""Student profiles and class-change approval requests."""

from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa

revision = "20261114_0016"
down_revision = "20261114_0015"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "students",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("student_no", sa.String(length=50), nullable=False),
        sa.Column("real_name", sa.String(length=50), nullable=False),
        sa.Column("phone", sa.String(length=20), nullable=False),
        sa.Column("class_id", sa.Integer(), sa.ForeignKey("classes.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_students_user_id", "students", ["user_id"], unique=True)
    op.create_index("ix_students_student_no", "students", ["student_no"], unique=True)
    op.create_index("ix_students_phone", "students", ["phone"], unique=True)
    op.create_index("ix_students_class_id", "students", ["class_id"])

    op.create_table(
        "class_change_requests",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("from_class_id", sa.Integer(), sa.ForeignKey("classes.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("to_class_id", sa.Integer(), sa.ForeignKey("classes.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="PENDING"),
        sa.Column("reject_reason", sa.String(length=255), nullable=True),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('PENDING','APPROVED','REJECTED')", name="ck_class_change_requests_status"),
        sa.CheckConstraint("from_class_id <> to_class_id", name="ck_class_change_requests_diff"),
    )
    op.create_index("ix_class_change_requests_user_id", "class_change_requests", ["user_id"])
    op.create_index("ix_class_change_requests_status", "class_change_requests", ["status"])

    # Preserve existing student users: profile + sole class_members when a class exists.
    bind = op.get_bind()
    first_class = bind.execute(sa.text("SELECT id FROM classes ORDER BY id ASC LIMIT 1")).scalar()
    if first_class is not None:
        now = datetime.now(timezone.utc)
        rows = bind.execute(
            sa.text(
                "SELECT u.id, u.username, "
                "(SELECT cm.class_id FROM class_members cm WHERE cm.user_id = u.id ORDER BY cm.class_id LIMIT 1) "
                "AS class_id "
                "FROM users u WHERE u.role = 'student' ORDER BY u.id"
            )
        ).fetchall()
        for user_id, username, member_class_id in rows:
            class_id = member_class_id or first_class
            bind.execute(
                sa.text(
                    "INSERT INTO students (user_id, student_no, real_name, phone, class_id, created_at, updated_at) "
                    "VALUES (:user_id, :student_no, :real_name, :phone, :class_id, :created_at, :updated_at)"
                ),
                {
                    "user_id": user_id,
                    "student_no": username,
                    "real_name": username,
                    "phone": f"1{user_id:010d}",
                    "class_id": class_id,
                    "created_at": now,
                    "updated_at": now,
                },
            )
            if member_class_id is None:
                bind.execute(
                    sa.text(
                        "INSERT INTO class_members (class_id, user_id, created_at) "
                        "VALUES (:class_id, :user_id, :created_at)"
                    ),
                    {"class_id": class_id, "user_id": user_id, "created_at": now},
                )


def downgrade():
    op.drop_index("ix_class_change_requests_status", table_name="class_change_requests")
    op.drop_index("ix_class_change_requests_user_id", table_name="class_change_requests")
    op.drop_table("class_change_requests")
    op.drop_index("ix_students_class_id", table_name="students")
    op.drop_index("ix_students_phone", table_name="students")
    op.drop_index("ix_students_student_no", table_name="students")
    op.drop_index("ix_students_user_id", table_name="students")
    op.drop_table("students")

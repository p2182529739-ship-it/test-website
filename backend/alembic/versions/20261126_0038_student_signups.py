"""Add student_signups staging table for self-registration."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261126_0038"
down_revision = "20261126_0037"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "student_signups",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("real_name", sa.String(length=50), nullable=False),
        sa.Column("phone", sa.String(length=20), nullable=False),
        sa.Column("id_card", sa.String(length=32), nullable=False),
        sa.Column(
            "class_id",
            sa.Integer(),
            sa.ForeignKey("classes.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="PENDING"),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "reviewed_by",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reject_reason", sa.String(length=255), nullable=True),
        sa.Column("auto_approved", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("org_id", "id_card", name="uq_student_signups_org_id_card"),
        sa.UniqueConstraint("user_id", name="uq_student_signups_user_id"),
        sa.CheckConstraint(
            "status IN ('PENDING','APPROVED','REJECTED')",
            name="ck_student_signups_status",
        ),
    )
    op.create_index("ix_student_signups_org_id", "student_signups", ["org_id"])
    op.create_index("ix_student_signups_phone", "student_signups", ["phone"])
    op.create_index("ix_student_signups_id_card", "student_signups", ["id_card"])
    op.create_index("ix_student_signups_class_id", "student_signups", ["class_id"])
    op.create_index("ix_student_signups_status", "student_signups", ["status"])
    op.create_index("ix_student_signups_user_id", "student_signups", ["user_id"])
    op.create_index("ix_student_signups_org_status", "student_signups", ["org_id", "status"])
    op.create_index("ix_student_signups_org_phone", "student_signups", ["org_id", "phone"])

    # Backfill pending self-registrations already sitting on students.
    op.execute(
        sa.text(
            """
            INSERT INTO student_signups (
                org_id, real_name, phone, id_card, class_id, password_hash,
                status, user_id, reviewed_by, reviewed_at, reject_reason,
                auto_approved, created_at, updated_at
            )
            SELECT
                u.org_id,
                s.real_name,
                s.phone,
                COALESCE(s.id_card, 'LEGACY-PENDING-' || s.id::text),
                s.class_id,
                u.password_hash,
                s.status,
                s.user_id,
                s.reviewed_by,
                s.reviewed_at,
                s.reject_reason,
                false,
                s.created_at,
                s.updated_at
            FROM students s
            JOIN users u ON u.id = s.user_id
            WHERE s.status = 'PENDING'
              AND NOT EXISTS (
                SELECT 1 FROM student_signups x
                WHERE x.org_id = u.org_id AND x.id_card = COALESCE(s.id_card, 'LEGACY-PENDING-' || s.id::text)
              )
            """
        )
    )


def downgrade() -> None:
    op.drop_table("student_signups")

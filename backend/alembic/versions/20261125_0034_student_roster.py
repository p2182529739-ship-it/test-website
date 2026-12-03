"""Student roster mirror + student registration review status."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261125_0034"
down_revision = "20261125_0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "roster_import_batches",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("filename", sa.String(length=255), nullable=False),
        sa.Column("total_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("success_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_rows", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.Column(
            "created_by",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index(
        "ix_roster_import_batches_org_created",
        "roster_import_batches",
        ["org_id", "created_at"],
    )

    op.create_table(
        "roster_students",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("student_no", sa.String(length=50), nullable=False),
        sa.Column("real_name", sa.String(length=50), nullable=False),
        sa.Column("id_card", sa.String(length=32), nullable=True),
        sa.Column("phone", sa.String(length=20), nullable=True),
        sa.Column("school_name", sa.String(length=120), nullable=True),
        sa.Column("major_name", sa.String(length=120), nullable=True),
        sa.Column("class_name", sa.String(length=255), nullable=False),
        sa.Column("external_ref", sa.String(length=100), nullable=True),
        sa.Column(
            "batch_id",
            sa.Integer(),
            sa.ForeignKey("roster_import_batches.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "claimed_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("org_id", "student_no", name="uq_roster_students_org_student_no"),
    )
    op.create_index("ix_roster_students_org_id", "roster_students", ["org_id"])
    op.create_index("ix_roster_students_student_no", "roster_students", ["student_no"])
    op.create_index("ix_roster_students_id_card", "roster_students", ["id_card"])
    op.create_index("ix_roster_students_claimed_user_id", "roster_students", ["claimed_user_id"])
    op.create_index("ix_roster_students_batch_id", "roster_students", ["batch_id"])

    op.add_column(
        "students",
        sa.Column("status", sa.String(length=20), nullable=False, server_default="APPROVED"),
    )
    op.add_column(
        "students",
        sa.Column(
            "reviewed_by",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column("students", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("students", sa.Column("reject_reason", sa.String(length=255), nullable=True))
    op.create_check_constraint(
        "ck_students_status",
        "students",
        "status IN ('PENDING', 'APPROVED', 'REJECTED')",
    )
    op.create_index("ix_students_status", "students", ["status"])
    op.execute("UPDATE students SET status = 'APPROVED' WHERE status IS NULL OR status = ''")
    op.alter_column("students", "status", server_default=None)


def downgrade() -> None:
    op.drop_index("ix_students_status", table_name="students")
    op.drop_constraint("ck_students_status", "students", type_="check")
    op.drop_column("students", "reject_reason")
    op.drop_column("students", "reviewed_at")
    op.drop_column("students", "reviewed_by")
    op.drop_column("students", "status")

    op.drop_index("ix_roster_students_batch_id", table_name="roster_students")
    op.drop_index("ix_roster_students_claimed_user_id", table_name="roster_students")
    op.drop_index("ix_roster_students_id_card", table_name="roster_students")
    op.drop_index("ix_roster_students_student_no", table_name="roster_students")
    op.drop_index("ix_roster_students_org_id", table_name="roster_students")
    op.drop_table("roster_students")

    op.drop_index("ix_roster_import_batches_org_created", table_name="roster_import_batches")
    op.drop_table("roster_import_batches")

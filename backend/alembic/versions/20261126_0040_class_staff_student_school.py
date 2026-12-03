"""Move school/major to students; add class_staff for academic/instructor admins."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261126_0040"
down_revision = "20261126_0039"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("students", sa.Column("school_name", sa.String(length=120), nullable=True))
    op.add_column("students", sa.Column("major_name", sa.String(length=120), nullable=True))
    op.create_index("ix_students_school_name", "students", ["school_name"])
    op.create_index("ix_students_major_name", "students", ["major_name"])

    # Copy school/major from current class onto each student.
    op.execute(
        sa.text(
            """
            UPDATE students s
            SET school_name = c.school_name,
                major_name = c.major_name
            FROM classes c
            WHERE c.id = s.class_id
              AND (s.school_name IS NULL OR s.major_name IS NULL)
            """
        )
    )

    op.create_table(
        "class_staff",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "class_id",
            sa.Integer(),
            sa.ForeignKey("classes.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("class_id", "user_id", name="uq_class_staff_class_user"),
        sa.CheckConstraint(
            "role IN ('ACADEMIC','INSTRUCTOR')",
            name="ck_class_staff_role",
        ),
    )
    op.create_index("ix_class_staff_class_id", "class_staff", ["class_id"])
    op.create_index("ix_class_staff_user_id", "class_staff", ["user_id"])
    op.create_index("ix_class_staff_class_role", "class_staff", ["class_id", "role"])


def downgrade() -> None:
    op.drop_table("class_staff")
    op.drop_index("ix_students_major_name", table_name="students")
    op.drop_index("ix_students_school_name", table_name="students")
    op.drop_column("students", "major_name")
    op.drop_column("students", "school_name")

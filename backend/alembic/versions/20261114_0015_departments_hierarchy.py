"""Departments hierarchy; bind admins to department_id; seed china as supervisory."""

from datetime import datetime, timezone

from alembic import op
import sqlalchemy as sa

revision = "20261114_0015"
down_revision = "20261114_0014"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "departments",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("is_supervisory", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_system", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("code", name="uq_departments_code"),
        sa.UniqueConstraint("name", name="uq_departments_name"),
    )
    op.create_index("ix_departments_is_active", "departments", ["is_active"])

    now = datetime.now(timezone.utc)
    departments = sa.table(
        "departments",
        sa.column("id", sa.Integer),
        sa.column("code", sa.String),
        sa.column("name", sa.String),
        sa.column("is_supervisory", sa.Boolean),
        sa.column("is_system", sa.Boolean),
        sa.column("is_active", sa.Boolean),
        sa.column("sort_order", sa.Integer),
        sa.column("created_at", sa.DateTime),
    )
    op.bulk_insert(
        departments,
        [
            {
                "id": 1,
                "code": "SUPERVISORY",
                "name": "主管部门",
                "is_supervisory": True,
                "is_system": True,
                "is_active": True,
                "sort_order": 1,
                "created_at": now,
            },
            {
                "id": 2,
                "code": "ACADEMIC",
                "name": "教务部门",
                "is_supervisory": False,
                "is_system": True,
                "is_active": True,
                "sort_order": 2,
                "created_at": now,
            },
            {
                "id": 3,
                "code": "INSTRUCTOR",
                "name": "讲师部门",
                "is_supervisory": False,
                "is_system": True,
                "is_active": True,
                "sort_order": 3,
                "created_at": now,
            },
        ],
    )
    op.execute(sa.text("SELECT setval(pg_get_serial_sequence('departments', 'id'), 3, true)"))

    op.add_column("admins", sa.Column("department_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_admins_department_id",
        "admins",
        "departments",
        ["department_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index("ix_admins_department_id", "admins", ["department_id"])

    # Map legacy free-text department names when possible; default to 教务.
    op.execute(
        sa.text(
            """
            UPDATE admins AS a
            SET department_id = COALESCE(
                (SELECT d.id FROM departments d WHERE d.name = a.department LIMIT 1),
                2
            )
            """
        )
    )
    op.alter_column("admins", "department_id", nullable=False)
    op.drop_column("admins", "department")

    # Ensure existing admin login user `china` has a supervisory admin profile.
    op.execute(
        sa.text(
            """
            INSERT INTO admins (
                user_id, account, real_name, phone, id_card, department_id,
                status, reviewed_at, created_at
            )
            SELECT
                u.id,
                u.username,
                '主管部门管理员',
                '19900000001',
                '110101199001010028',
                1,
                'APPROVED',
                NOW(),
                NOW()
            FROM users u
            WHERE u.username = 'china'
              AND u.role = 'admin'
              AND NOT EXISTS (SELECT 1 FROM admins a WHERE a.user_id = u.id)
            """
        )
    )
    op.execute(sa.text("UPDATE users SET is_active = true WHERE username = 'china' AND role = 'admin'"))


def downgrade():
    op.add_column("admins", sa.Column("department", sa.String(length=100), nullable=True))
    op.execute(
        sa.text(
            """
            UPDATE admins AS a
            SET department = COALESCE(
                (SELECT d.name FROM departments d WHERE d.id = a.department_id),
                '教务部门'
            )
            """
        )
    )
    op.alter_column("admins", "department", nullable=False)
    op.drop_constraint("fk_admins_department_id", "admins", type_="foreignkey")
    op.drop_index("ix_admins_department_id", table_name="admins")
    op.drop_column("admins", "department_id")
    op.drop_index("ix_departments_is_active", table_name="departments")
    op.drop_table("departments")

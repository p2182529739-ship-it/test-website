"""Remap student login username from student_no to phone."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261126_0036"
down_revision = "20261125_0035"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Point student users.username/email at phone; keep student_no as roster key only."""
    conn = op.get_bind()
    rows = conn.execute(
        sa.text(
            """
            SELECT u.id AS user_id, u.username, s.student_no, s.phone
            FROM users u
            JOIN students s ON s.user_id = u.id
            WHERE u.role = 'student'
              AND s.phone IS NOT NULL
              AND btrim(s.phone) <> ''
            """
        )
    ).mappings().all()

    for row in rows:
        phone = str(row["phone"]).strip()
        if not phone or row["username"] == phone:
            continue
        taken = conn.execute(
            sa.text("SELECT id FROM users WHERE username = :phone AND id <> :uid LIMIT 1"),
            {"phone": phone, "uid": row["user_id"]},
        ).first()
        if taken is not None:
            # Skip ambiguous remaps; leave admin to resolve manually.
            continue
        conn.execute(
            sa.text(
                """
                UPDATE users
                SET username = :phone,
                    email = :email
                WHERE id = :uid
                """
            ),
            {
                "phone": phone,
                "email": f"{phone}@students.example.com",
                "uid": row["user_id"],
            },
        )


def downgrade() -> None:
    """Best-effort restore username to student_no when safe."""
    conn = op.get_bind()
    rows = conn.execute(
        sa.text(
            """
            SELECT u.id AS user_id, u.username, s.student_no, s.phone
            FROM users u
            JOIN students s ON s.user_id = u.id
            WHERE u.role = 'student'
              AND s.student_no IS NOT NULL
              AND btrim(s.student_no) <> ''
            """
        )
    ).mappings().all()

    for row in rows:
        student_no = str(row["student_no"]).strip()
        if not student_no or row["username"] == student_no:
            continue
        taken = conn.execute(
            sa.text("SELECT id FROM users WHERE username = :sno AND id <> :uid LIMIT 1"),
            {"sno": student_no, "uid": row["user_id"]},
        ).first()
        if taken is not None:
            continue
        conn.execute(
            sa.text(
                """
                UPDATE users
                SET username = :sno,
                    email = :email
                WHERE id = :uid
                """
            ),
            {
                "sno": student_no,
                "email": f"{student_no}@students.example.com",
                "uid": row["user_id"],
            },
        )

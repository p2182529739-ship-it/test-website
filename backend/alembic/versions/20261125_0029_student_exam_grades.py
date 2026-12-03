"""Add student_exam_grades projection + attempt lookup indexes."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261125_0029"
down_revision = "20261125_0028"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "student_exam_grades",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "student_id",
            sa.Integer(),
            sa.ForeignKey("students.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "exam_id",
            sa.Integer(),
            sa.ForeignKey("exams.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "attempt_id",
            sa.Integer(),
            sa.ForeignKey("exam_attempts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("exam_title", sa.String(length=200), nullable=False),
        sa.Column(
            "class_id",
            sa.Integer(),
            sa.ForeignKey("classes.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("class_name", sa.String(length=120), nullable=True),
        sa.Column("student_no", sa.String(length=64), nullable=False),
        sa.Column("student_name", sa.String(length=120), nullable=False),
        sa.Column("attempt_status", sa.String(length=20), nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("total_score", sa.Integer(), nullable=True),
        sa.Column("max_score", sa.Integer(), nullable=False),
        sa.Column("scoring_status", sa.String(length=20), nullable=False),
        sa.Column("objective_score", sa.Integer(), nullable=True),
        sa.Column("subjective_score", sa.Integer(), nullable=True),
        sa.Column(
            "pending_manual_count",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("attempt_id", name="uq_student_exam_grades_attempt_id"),
        sa.UniqueConstraint("user_id", "exam_id", name="uq_student_exam_grades_user_exam"),
        sa.CheckConstraint(
            "attempt_status IN ('SUBMITTED', 'TIMED_OUT')",
            name="ck_student_exam_grades_attempt_status",
        ),
        sa.CheckConstraint(
            "scoring_status IN ('PENDING_GRADE', 'GRADED', 'PUBLISHED')",
            name="ck_student_exam_grades_scoring_status",
        ),
        sa.CheckConstraint("max_score >= 0", name="ck_student_exam_grades_max_score"),
        sa.CheckConstraint(
            "pending_manual_count >= 0",
            name="ck_student_exam_grades_pending_manual",
        ),
        sa.CheckConstraint(
            "total_score IS NULL OR total_score >= 0",
            name="ck_student_exam_grades_total_score",
        ),
    )
    op.create_index(
        "ix_student_exam_grades_org_user_submitted",
        "student_exam_grades",
        ["org_id", "user_id", "submitted_at"],
    )
    op.create_index(
        "ix_student_exam_grades_org_exam_score",
        "student_exam_grades",
        ["org_id", "exam_id", "total_score"],
    )
    op.create_index(
        "ix_student_exam_grades_org_class_exam",
        "student_exam_grades",
        ["org_id", "class_id", "exam_id"],
    )
    op.create_index(
        "ix_student_exam_grades_org_student_no",
        "student_exam_grades",
        ["org_id", "student_no"],
    )

    # Attempt lookup helpers for archive / admin lists.
    op.create_index(
        "ix_exam_attempts_user_submitted",
        "exam_attempts",
        ["user_id", "submitted_at"],
    )
    op.create_index(
        "ix_exam_attempts_exam_status",
        "exam_attempts",
        ["exam_id", "status"],
    )
    op.create_index(
        "ix_attempt_answers_exam_question_id",
        "attempt_answers",
        ["exam_question_id"],
    )

    # Backfill historical submitted / timed-out attempts.
    conn = op.get_bind()
    attempts = conn.execute(
        sa.text(
            """
            SELECT a.id
            FROM exam_attempts a
            WHERE a.status IN ('SUBMITTED', 'TIMED_OUT')
              AND a.submitted_at IS NOT NULL
            ORDER BY a.id
            """
        )
    ).fetchall()

    for (attempt_id,) in attempts:
        row = conn.execute(
            sa.text(
                """
                SELECT
                  a.id AS attempt_id,
                  a.user_id,
                  a.exam_id,
                  a.status AS attempt_status,
                  a.submitted_at,
                  a.total_score,
                  a.max_score,
                  e.org_id,
                  e.title AS exam_title,
                  e.scores_published,
                  s.id AS student_id,
                  COALESCE(s.student_no, u.username) AS student_no,
                  COALESCE(s.real_name, u.username) AS student_name,
                  COALESCE(ep.class_id, s.class_id) AS class_id,
                  COALESCE(c_ep.name, c_s.name) AS class_name
                FROM exam_attempts a
                JOIN exams e ON e.id = a.exam_id
                JOIN users u ON u.id = a.user_id
                LEFT JOIN students s ON s.user_id = a.user_id
                LEFT JOIN exam_participants ep
                  ON ep.exam_id = a.exam_id AND ep.user_id = a.user_id
                LEFT JOIN classes c_ep ON c_ep.id = ep.class_id
                LEFT JOIN classes c_s ON c_s.id = s.class_id
                WHERE a.id = :attempt_id
                """
            ),
            {"attempt_id": attempt_id},
        ).mappings().first()
        if row is None:
            continue

        pending = conn.execute(
            sa.text(
                """
                SELECT COUNT(*) FROM (
                  SELECT eq.id
                  FROM exam_questions eq
                  LEFT JOIN exam_question_snapshots snap
                    ON snap.exam_question_id = eq.id
                  LEFT JOIN questions q ON q.id = eq.question_id
                  LEFT JOIN attempt_answers aa
                    ON aa.attempt_id = :attempt_id
                   AND aa.exam_question_id = eq.id
                  WHERE eq.exam_id = :exam_id
                    AND COALESCE(snap.type, q.type) IN ('SHORT_ANSWER', 'PROGRAMMING')
                    AND (
                      aa.id IS NULL
                      OR aa.earned_score IS NULL
                      OR (
                        COALESCE(snap.type, q.type) = 'SHORT_ANSWER'
                        AND aa.graded_at IS NULL
                      )
                    )
                ) pending
                """
            ),
            {"attempt_id": attempt_id, "exam_id": row["exam_id"]},
        ).scalar() or 0

        if pending > 0:
            scoring_status = "PENDING_GRADE"
        elif row["scores_published"]:
            scoring_status = "PUBLISHED"
        else:
            scoring_status = "GRADED"

        conn.execute(
            sa.text(
                """
                INSERT INTO student_exam_grades (
                  org_id, user_id, student_id, exam_id, attempt_id,
                  exam_title, class_id, class_name, student_no, student_name,
                  attempt_status, submitted_at, total_score, max_score,
                  scoring_status, objective_score, subjective_score,
                  pending_manual_count, synced_at
                ) VALUES (
                  :org_id, :user_id, :student_id, :exam_id, :attempt_id,
                  :exam_title, :class_id, :class_name, :student_no, :student_name,
                  :attempt_status, :submitted_at, :total_score, :max_score,
                  :scoring_status, NULL, NULL,
                  :pending_manual_count, NOW()
                )
                ON CONFLICT (attempt_id) DO NOTHING
                """
            ),
            {
                "org_id": row["org_id"],
                "user_id": row["user_id"],
                "student_id": row["student_id"],
                "exam_id": row["exam_id"],
                "attempt_id": row["attempt_id"],
                "exam_title": (row["exam_title"] or "")[:200],
                "class_id": row["class_id"],
                "class_name": (row["class_name"] or None),
                "student_no": (row["student_no"] or "")[:64],
                "student_name": (row["student_name"] or "")[:120],
                "attempt_status": row["attempt_status"],
                "submitted_at": row["submitted_at"],
                "total_score": row["total_score"],
                "max_score": row["max_score"],
                "scoring_status": scoring_status,
                "pending_manual_count": int(pending),
            },
        )


def downgrade() -> None:
    op.drop_index("ix_attempt_answers_exam_question_id", table_name="attempt_answers")
    op.drop_index("ix_exam_attempts_exam_status", table_name="exam_attempts")
    op.drop_index("ix_exam_attempts_user_submitted", table_name="exam_attempts")
    op.drop_index(
        "ix_student_exam_grades_org_student_no", table_name="student_exam_grades"
    )
    op.drop_index(
        "ix_student_exam_grades_org_class_exam", table_name="student_exam_grades"
    )
    op.drop_index(
        "ix_student_exam_grades_org_exam_score", table_name="student_exam_grades"
    )
    op.drop_index(
        "ix_student_exam_grades_org_user_submitted", table_name="student_exam_grades"
    )
    op.drop_table("student_exam_grades")

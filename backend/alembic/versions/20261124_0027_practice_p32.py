"""P3.2 practice: favorites, notes, problem sets, daily challenge."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261124_0027"
down_revision = "20261124_0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "practice_favorites",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "question_id",
            sa.Integer(),
            sa.ForeignKey("questions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "question_id", name="uq_practice_favorites_user_question"),
    )
    op.create_index("ix_practice_favorites_user_id", "practice_favorites", ["user_id"])

    op.create_table(
        "practice_notes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "question_id",
            sa.Integer(),
            sa.ForeignKey("questions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("body", sa.Text(), nullable=False, server_default=""),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("user_id", "question_id", name="uq_practice_notes_user_question"),
    )
    op.create_index("ix_practice_notes_user_id", "practice_notes", ["user_id"])

    op.create_table(
        "practice_problem_sets",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "owner_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("visibility", sa.String(length=20), nullable=False, server_default="PRIVATE"),
        sa.Column("created_by_role", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "visibility IN ('PRIVATE', 'ORG')",
            name="ck_practice_problem_sets_visibility",
        ),
        sa.CheckConstraint(
            "created_by_role IN ('student', 'admin')",
            name="ck_practice_problem_sets_role",
        ),
    )
    op.create_index("ix_practice_problem_sets_org_id", "practice_problem_sets", ["org_id"])
    op.create_index("ix_practice_problem_sets_owner", "practice_problem_sets", ["owner_user_id"])

    op.create_table(
        "practice_problem_set_items",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "set_id",
            sa.Integer(),
            sa.ForeignKey("practice_problem_sets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "question_id",
            sa.Integer(),
            sa.ForeignKey("questions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.UniqueConstraint("set_id", "position", name="uq_practice_set_items_set_position"),
        sa.UniqueConstraint("set_id", "question_id", name="uq_practice_set_items_set_question"),
        sa.CheckConstraint("position >= 1", name="ck_practice_set_items_position"),
    )
    op.create_index("ix_practice_set_items_set_id", "practice_problem_set_items", ["set_id"])

    op.create_table(
        "practice_problem_set_progress",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "set_id",
            sa.Integer(),
            sa.ForeignKey("practice_problem_sets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("solved_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("set_id", "user_id", name="uq_practice_set_progress_set_user"),
    )
    op.create_index(
        "ix_practice_set_progress_user_id", "practice_problem_set_progress", ["user_id"]
    )

    op.create_table(
        "practice_daily_challenges",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("challenge_date", sa.Date(), nullable=False),
        sa.Column(
            "question_id",
            sa.Integer(),
            sa.ForeignKey("questions.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "created_by",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("org_id", "challenge_date", name="uq_practice_daily_org_date"),
    )
    op.create_index(
        "ix_practice_daily_org_date",
        "practice_daily_challenges",
        ["org_id", "challenge_date"],
    )

    op.create_table(
        "practice_daily_completions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("challenge_date", sa.Date(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "user_id", "challenge_date", name="uq_practice_daily_completion_user_date"
        ),
    )
    op.create_index(
        "ix_practice_daily_completion_user", "practice_daily_completions", ["user_id"]
    )

    op.add_column(
        "practice_sessions",
        sa.Column(
            "source_set_id",
            sa.Integer(),
            sa.ForeignKey("practice_problem_sets.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )


def downgrade() -> None:
    op.drop_column("practice_sessions", "source_set_id")
    op.drop_index("ix_practice_daily_completion_user", table_name="practice_daily_completions")
    op.drop_table("practice_daily_completions")
    op.drop_index("ix_practice_daily_org_date", table_name="practice_daily_challenges")
    op.drop_table("practice_daily_challenges")
    op.drop_index("ix_practice_set_progress_user_id", table_name="practice_problem_set_progress")
    op.drop_table("practice_problem_set_progress")
    op.drop_index("ix_practice_set_items_set_id", table_name="practice_problem_set_items")
    op.drop_table("practice_problem_set_items")
    op.drop_index("ix_practice_problem_sets_owner", table_name="practice_problem_sets")
    op.drop_index("ix_practice_problem_sets_org_id", table_name="practice_problem_sets")
    op.drop_table("practice_problem_sets")
    op.drop_index("ix_practice_notes_user_id", table_name="practice_notes")
    op.drop_table("practice_notes")
    op.drop_index("ix_practice_favorites_user_id", table_name="practice_favorites")
    op.drop_table("practice_favorites")

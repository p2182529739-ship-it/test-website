"""Add learning_stages and question_stages (P5-B acceptance 03)."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261124_0021"
down_revision = "20261123_0020"
branch_labels = None
depends_on = None


DEFAULT_STAGES: list[tuple[str, str | None, int]] = [
    # (name, parent_name_or_None, sort_order) — parents first
    ("基础阶段", None, 10),
    ("C语言基础", "基础阶段", 11),
    ("Linux基础", "基础阶段", 12),
    ("计算机基础", "基础阶段", 13),
    ("进阶阶段", None, 20),
    ("Linux应用开发", "进阶阶段", 21),
    ("网络编程", "进阶阶段", 22),
    ("C++开发", "进阶阶段", 23),
    ("项目实战阶段", None, 30),
    ("嵌入式项目", "项目实战阶段", 31),
    ("综合项目开发", "项目实战阶段", 32),
]


def upgrade() -> None:
    op.create_table(
        "learning_stages",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("parent_id", sa.Integer(), nullable=True),
        sa.Column("full_path", sa.String(length=1000), nullable=True),
        sa.Column("depth", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["learning_stages.id"],
            name="fk_learning_stages_parent_id",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("depth >= 0", name="ck_learning_stages_depth"),
    )
    op.create_index("ix_learning_stages_parent_id", "learning_stages", ["parent_id"])
    op.create_index(
        "uq_learning_stages_parent_name",
        "learning_stages",
        ["parent_id", "name"],
        unique=True,
        postgresql_where=sa.text("parent_id IS NOT NULL"),
    )
    op.create_index(
        "uq_learning_stages_root_name",
        "learning_stages",
        ["name"],
        unique=True,
        postgresql_where=sa.text("parent_id IS NULL"),
    )

    op.create_table(
        "question_stages",
        sa.Column("question_id", sa.Integer(), nullable=False),
        sa.Column("stage_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["question_id"],
            ["questions.id"],
            name="fk_question_stages_question_id",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["stage_id"],
            ["learning_stages.id"],
            name="fk_question_stages_stage_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("question_id", "stage_id", name="pk_question_stages"),
    )
    op.create_index("ix_question_stages_stage_id", "question_stages", ["stage_id"])

    stages = sa.table(
        "learning_stages",
        sa.column("id", sa.Integer),
        sa.column("name", sa.String),
        sa.column("parent_id", sa.Integer),
        sa.column("full_path", sa.String),
        sa.column("depth", sa.Integer),
        sa.column("sort_order", sa.Integer),
        sa.column("is_active", sa.Boolean),
    )
    conn = op.get_bind()
    id_by_name: dict[str, int] = {}
    for name, parent_name, sort_order in DEFAULT_STAGES:
        parent_id = id_by_name[parent_name] if parent_name else None
        depth = 0 if parent_id is None else 1
        full_path = name if parent_id is None else f"{parent_name} / {name}"
        result = conn.execute(
            stages.insert()
            .values(
                name=name,
                parent_id=parent_id,
                full_path=full_path,
                depth=depth,
                sort_order=sort_order,
                is_active=True,
            )
            .returning(stages.c.id)
        )
        row = result.first()
        if row is not None:
            id_by_name[name] = int(row[0])


def downgrade() -> None:
    op.drop_table("question_stages")
    op.drop_index("uq_learning_stages_root_name", table_name="learning_stages")
    op.drop_index("uq_learning_stages_parent_name", table_name="learning_stages")
    op.drop_index("ix_learning_stages_parent_id", table_name="learning_stages")
    op.drop_table("learning_stages")

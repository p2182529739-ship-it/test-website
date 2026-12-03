"""Add exam_categories and question_categories (P5-B acceptance 19)."""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "20261124_0022"
down_revision = "20261124_0021"
branch_labels = None
depends_on = None


DEFAULT_CATEGORIES: list[tuple[str, str | None, int]] = [
    # (name, parent_name_or_None, sort_order) — parents first
    ("知识点考试", None, 10),
    ("C语言考试", "知识点考试", 11),
    ("Linux考试", "知识点考试", 12),
    ("C++考试", "知识点考试", 13),
    ("嵌入式考试", "知识点考试", 14),
    ("企业招聘", None, 20),
    ("公司笔试题", "企业招聘", 21),
    ("技术面试题", "企业招聘", 22),
    ("综合能力题", "企业招聘", 23),
    ("课程考核", None, 30),
    ("阶段测试", "课程考核", 31),
    ("章节测试", "课程考核", 32),
    ("结课考试", "课程考核", 33),
    ("其他分类", None, 40),
]


def upgrade() -> None:
    op.create_table(
        "exam_categories",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("parent_id", sa.Integer(), nullable=True),
        sa.Column("full_path", sa.String(length=1000), nullable=True),
        sa.Column("depth", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sort_order", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.ForeignKeyConstraint(
            ["parent_id"],
            ["exam_categories.id"],
            name="fk_exam_categories_parent_id",
            ondelete="RESTRICT",
        ),
        sa.CheckConstraint("depth >= 0", name="ck_exam_categories_depth"),
    )
    op.create_index("ix_exam_categories_parent_id", "exam_categories", ["parent_id"])
    op.create_index(
        "uq_exam_categories_parent_name",
        "exam_categories",
        ["parent_id", "name"],
        unique=True,
        postgresql_where=sa.text("parent_id IS NOT NULL"),
    )
    op.create_index(
        "uq_exam_categories_root_name",
        "exam_categories",
        ["name"],
        unique=True,
        postgresql_where=sa.text("parent_id IS NULL"),
    )

    op.create_table(
        "question_categories",
        sa.Column("question_id", sa.Integer(), nullable=False),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["question_id"],
            ["questions.id"],
            name="fk_question_categories_question_id",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["category_id"],
            ["exam_categories.id"],
            name="fk_question_categories_category_id",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("question_id", "category_id", name="pk_question_categories"),
    )
    op.create_index("ix_question_categories_category_id", "question_categories", ["category_id"])

    categories = sa.table(
        "exam_categories",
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
    for name, parent_name, sort_order in DEFAULT_CATEGORIES:
        parent_id = id_by_name[parent_name] if parent_name else None
        depth = 0 if parent_id is None else 1
        full_path = name if parent_id is None else f"{parent_name} / {name}"
        result = conn.execute(
            categories.insert()
            .values(
                name=name,
                parent_id=parent_id,
                full_path=full_path,
                depth=depth,
                sort_order=sort_order,
                is_active=True,
            )
            .returning(categories.c.id)
        )
        row = result.first()
        if row is not None:
            id_by_name[name] = int(row[0])


def downgrade() -> None:
    op.drop_table("question_categories")
    op.drop_index("uq_exam_categories_root_name", table_name="exam_categories")
    op.drop_index("uq_exam_categories_parent_name", table_name="exam_categories")
    op.drop_index("ix_exam_categories_parent_id", table_name="exam_categories")
    op.drop_table("exam_categories")

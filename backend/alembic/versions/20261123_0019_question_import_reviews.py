"""Add content_hash and question_import_reviews for duplicate import review."""

from __future__ import annotations

import hashlib
import json

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "20261123_0019"
down_revision = "20261117_0018"
branch_labels = None
depends_on = None


def _normalize_whitespace(text: str) -> str:
    return " ".join((text or "").split())


def _fingerprint(question_type: str, title: str, content: str, answer) -> str:
    payload = {
        "type": question_type,
        "title": _normalize_whitespace(title).casefold(),
        "content": _normalize_whitespace(content).casefold(),
        "answer": answer,
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def upgrade():
    op.add_column("questions", sa.Column("content_hash", sa.String(length=64), nullable=True))
    op.create_index("ix_questions_content_hash", "questions", ["content_hash"])

    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id, type, title, content, answer FROM questions")).mappings().all()
    for row in rows:
        digest = _fingerprint(row["type"], row["title"], row["content"], row["answer"])
        conn.execute(
            sa.text("UPDATE questions SET content_hash = :digest WHERE id = :id"),
            {"digest": digest, "id": row["id"]},
        )

    json_type = sa.JSON().with_variant(postgresql.JSONB(), "postgresql")
    op.create_table(
        "question_import_reviews",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="PENDING"),
        sa.Column("source_name", sa.String(length=255), nullable=True),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        sa.Column("duplicate_of_id", sa.Integer(), sa.ForeignKey("questions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("payload", json_type, nullable=False),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False),
        sa.Column("reviewed_by", sa.Integer(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_question_id", sa.Integer(), sa.ForeignKey("questions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("review_note", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('PENDING','APPROVED','REJECTED')",
            name="ck_question_import_reviews_status",
        ),
    )
    op.create_index("ix_question_import_reviews_content_hash", "question_import_reviews", ["content_hash"])
    op.create_index("ix_question_import_reviews_duplicate_of_id", "question_import_reviews", ["duplicate_of_id"])


def downgrade():
    op.drop_index("ix_question_import_reviews_duplicate_of_id", table_name="question_import_reviews")
    op.drop_index("ix_question_import_reviews_content_hash", table_name="question_import_reviews")
    op.drop_table("question_import_reviews")
    op.drop_index("ix_questions_content_hash", table_name="questions")
    op.drop_column("questions", "content_hash")

"""Keep students.class_id and class_members in sync. ORM-only, bound parameters."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .org_models import ClassMember


def set_student_class_membership(db: Session, *, user_id: int, class_id: int) -> None:
    """Make `class_id` the sole membership for this student user."""
    existing = db.scalars(select(ClassMember).where(ClassMember.user_id == user_id)).all()
    for row in existing:
        if row.class_id != class_id:
            db.delete(row)
    current = db.scalar(
        select(ClassMember).where(ClassMember.user_id == user_id, ClassMember.class_id == class_id)
    )
    if current is None:
        db.add(
            ClassMember(
                class_id=class_id,
                user_id=user_id,
                created_at=datetime.now(timezone.utc),
            )
        )

"""Historical exam archival helpers."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .exam_access import as_aware
from .exam_models import Exam


def archive_due_at(exam: Exam) -> datetime | None:
    ends = as_aware(exam.ends_at)
    if ends is None:
        return None
    return ends + timedelta(days=settings.archive_after_days)


def maybe_archive_exam(exam: Exam, now: datetime | None = None) -> bool:
    """Archive one exam in-memory when due. Caller must commit."""
    if exam.status != "PUBLISHED" or exam.archive_status == "ARCHIVED":
        return False
    due = archive_due_at(exam)
    if due is None:
        return False
    now = now or datetime.now(timezone.utc)
    if now < due:
        return False
    exam.archive_status = "ARCHIVED"
    exam.archived_at = now
    exam.student_paper_visible = False
    return True


def archive_due_exams(db: Session, org_id: int | None = None) -> int:
    now = datetime.now(timezone.utc)
    stmt = select(Exam).where(
        Exam.status == "PUBLISHED",
        Exam.archive_status == "ACTIVE",
        Exam.ends_at.is_not(None),
    )
    if org_id is not None:
        stmt = stmt.where(Exam.org_id == org_id)
    count = 0
    for exam in db.scalars(stmt).all():
        if maybe_archive_exam(exam, now=now):
            count += 1
    if count:
        db.commit()
    return count


def student_can_view_paper(exam: Exam) -> bool:
    if exam.archive_status == "ARCHIVED":
        return bool(exam.student_paper_visible)
    return True

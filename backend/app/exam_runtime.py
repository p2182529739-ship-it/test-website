"""Derived exam runtime status helpers (lifecycle display / filters)."""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .exam_access import as_aware
from .exam_models import Exam, ExamAssignee, ExamCategoryLink, ExamParticipant
from .org_models import ClassRoom
from .question_models import ExamCategory

RuntimeStatus = str  # DRAFT | SCHEDULED | ONGOING | ENDED | ARCHIVED


def compute_runtime_status(exam: Exam, now: datetime | None = None) -> RuntimeStatus:
    """Derive lifecycle status from publish + schedule + archive fields."""
    clock = now or datetime.now(timezone.utc)
    if getattr(exam, "archive_status", "ACTIVE") == "ARCHIVED":
        return "ARCHIVED"
    if exam.status != "PUBLISHED":
        return "DRAFT"
    starts = as_aware(exam.starts_at)
    ends = as_aware(exam.ends_at)
    if starts is not None and clock < starts:
        return "SCHEDULED"
    if ends is not None and clock > ends:
        return "ENDED"
    return "ONGOING"


def _category_payload(db: Session | None, exam_id: int) -> tuple[list[int], list[dict]]:
    if db is None:
        return [], []
    links = db.scalars(select(ExamCategoryLink).where(ExamCategoryLink.exam_id == exam_id)).all()
    if not links:
        return [], []
    ids = [link.category_id for link in links]
    cats = db.scalars(select(ExamCategory).where(ExamCategory.id.in_(ids))).all()
    by_id = {c.id: c for c in cats}
    briefs = []
    for cid in ids:
        cat = by_id.get(cid)
        if cat is None:
            continue
        briefs.append({"id": cat.id, "name": cat.name, "full_path": cat.full_path})
    return ids, briefs


def _class_names(db: Session | None, exam: Exam) -> list[str]:
    if db is None:
        return []
    class_ids: list[int] = []
    if exam.status == "PUBLISHED":
        class_ids = list(
            db.scalars(
                select(ExamParticipant.class_id)
                .where(
                    ExamParticipant.exam_id == exam.id,
                    ExamParticipant.class_id.is_not(None),
                )
                .distinct()
            ).all()
        )
    if not class_ids:
        class_ids = list(
            db.scalars(
                select(ExamAssignee.class_id).where(
                    ExamAssignee.exam_id == exam.id,
                    ExamAssignee.class_id.is_not(None),
                )
            ).all()
        )
    class_ids = [cid for cid in class_ids if cid is not None]
    if not class_ids:
        return []
    rooms = db.scalars(select(ClassRoom).where(ClassRoom.id.in_(class_ids))).all()
    by_id = {r.id: r.name for r in rooms}
    return [by_id[cid] for cid in class_ids if cid in by_id]


def _assignee_kind(db: Session | None, exam: Exam) -> str:
    if db is None:
        return "OPEN"
    rows = db.scalars(select(ExamAssignee).where(ExamAssignee.exam_id == exam.id)).all()
    if not rows:
        return "OPEN"
    has_class = any(row.class_id is not None for row in rows)
    has_user = any(row.user_id is not None for row in rows)
    if has_class and has_user:
        return "MIXED"
    if has_class:
        return "CLASS"
    if has_user:
        return "MEMBERS"
    return "OPEN"


def exam_to_out(exam: Exam, db: Session | None = None) -> dict:
    """Serialize exam ORM row with derived runtime_status and lineage/category summary."""
    category_ids, categories = _category_payload(db, exam.id)
    root_id = exam.root_exam_id or exam.id
    lineage = 1
    if db is not None:
        from sqlalchemy import or_

        lineage = int(
            db.scalar(
                select(func.count())
                .select_from(Exam)
                .where(
                    Exam.org_id == exam.org_id,
                    Exam.deleted_at.is_(None),
                    or_(Exam.root_exam_id == root_id, Exam.id == root_id),
                )
            )
            or 1
        )
    mode = getattr(exam, "creation_mode", None) or "ORIGINAL"
    return {
        "id": exam.id,
        "title": exam.title,
        "description": exam.description,
        "duration_minutes": exam.duration_minutes,
        "status": exam.status,
        "org_id": exam.org_id,
        "starts_at": exam.starts_at,
        "ends_at": exam.ends_at,
        "archived_at": exam.archived_at,
        "archive_status": getattr(exam, "archive_status", "ACTIVE") or "ACTIVE",
        "student_paper_visible": bool(getattr(exam, "student_paper_visible", True)),
        "scores_published": bool(getattr(exam, "scores_published", False)),
        "focus_leave_limit": getattr(exam, "focus_leave_limit", None),
        "runtime_status": compute_runtime_status(exam),
        "source_exam_id": getattr(exam, "source_exam_id", None),
        "root_exam_id": root_id,
        "lineage_count": lineage,
        "sitting_count": lineage,
        "creation_mode": mode,
        "sitting_label": getattr(exam, "sitting_label", None),
        "assignee_kind": _assignee_kind(db, exam),
        "category_ids": category_ids,
        "categories": categories,
        "class_names": _class_names(db, exam),
        "created_by": exam.created_by,
        "created_at": exam.created_at,
    }

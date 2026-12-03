"""Admin recycle bin: list / restore / permanently delete soft-deleted questions and exams."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .admin_access import require_supervisory_admin
from .attempt_models import ExamAttempt
from .db import get_db
from .exam_models import Exam, ExamQuestion
from .models import User
from .practice_models import PracticeAnswer
from .question_models import Question
from .security import require_admin

router = APIRouter(prefix="/admin/recycle-bin", tags=["recycle-bin"])


class RecycleItem(BaseModel):
    item_type: Literal["question", "exam"]
    id: int
    title: str
    code: str | None = None
    status: str | None = None
    deleted_at: datetime
    deleted_by: int | None = None


class RecyclePage(BaseModel):
    items: list[RecycleItem]
    total: int
    page: int
    page_size: int


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _question_or_404(db: Session, question_id: int, *, deleted: bool) -> Question:
    q = db.get(Question, question_id)
    if q is None:
        raise HTTPException(status_code=404, detail="Question not found")
    is_deleted = q.deleted_at is not None
    if deleted and not is_deleted:
        raise HTTPException(status_code=404, detail="Question is not in the recycle bin")
    if not deleted and is_deleted:
        raise HTTPException(status_code=404, detail="Question not found")
    return q


def _exam_or_404(db: Session, exam_id: int, admin: User, *, deleted: bool) -> Exam:
    exam = db.get(Exam, exam_id)
    if exam is None or exam.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="Exam not found")
    is_deleted = exam.deleted_at is not None
    if deleted and not is_deleted:
        raise HTTPException(status_code=404, detail="Exam is not in the recycle bin")
    if not deleted and is_deleted:
        raise HTTPException(status_code=404, detail="Exam not found")
    return exam


@router.get("", response_model=RecyclePage)
def list_recycle_bin(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    item_type: Literal["question", "exam", "all"] = Query("all"),
    keyword: str | None = Query(default=None, max_length=100),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    items: list[RecycleItem] = []

    if item_type in ("question", "all"):
        q_stmt = select(Question).where(Question.deleted_at.is_not(None))
        if keyword:
            like = f"%{keyword}%"
            q_stmt = q_stmt.where(
                or_(
                    Question.title.ilike(like),
                    Question.question_code.ilike(like),
                    Question.content.ilike(like),
                )
            )
        for q in db.scalars(q_stmt.order_by(Question.deleted_at.desc())).all():
            items.append(
                RecycleItem(
                    item_type="question",
                    id=q.id,
                    title=q.title,
                    code=q.question_code,
                    status=q.type,
                    deleted_at=q.deleted_at,  # type: ignore[arg-type]
                    deleted_by=q.deleted_by,
                )
            )

    if item_type in ("exam", "all"):
        e_stmt = select(Exam).where(Exam.deleted_at.is_not(None), Exam.org_id == admin.org_id)
        if keyword:
            like = f"%{keyword}%"
            e_stmt = e_stmt.where(or_(Exam.title.ilike(like), Exam.description.ilike(like)))
        for exam in db.scalars(e_stmt.order_by(Exam.deleted_at.desc())).all():
            items.append(
                RecycleItem(
                    item_type="exam",
                    id=exam.id,
                    title=exam.title,
                    status=exam.status,
                    deleted_at=exam.deleted_at,  # type: ignore[arg-type]
                    deleted_by=exam.deleted_by,
                )
            )

    items.sort(key=lambda row: row.deleted_at, reverse=True)
    total = len(items)
    start = (page - 1) * page_size
    page_items = items[start : start + page_size]
    return RecyclePage(items=page_items, total=total, page=page, page_size=page_size)


@router.post("/questions/{question_id}/restore", status_code=200)
def restore_question(
    question_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    q = _question_or_404(db, question_id, deleted=True)
    q.deleted_at = None
    q.deleted_by = None
    db.commit()
    return {"id": q.id, "restored": True}


@router.delete("/questions/{question_id}", status_code=204)
def purge_question(
    question_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    q = _question_or_404(db, question_id, deleted=True)
    if db.scalar(select(ExamQuestion.id).where(ExamQuestion.question_id == question_id).limit(1)) is not None:
        raise HTTPException(
            status_code=409,
            detail="Question is referenced by an exam snapshot and cannot be permanently deleted; keep it in the recycle bin",
        )
    if db.scalar(select(PracticeAnswer.id).where(PracticeAnswer.question_id == question_id).limit(1)) is not None:
        raise HTTPException(
            status_code=409,
            detail="Question is referenced by practice history and cannot be permanently deleted; keep it in the recycle bin",
        )
    try:
        db.delete(q)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Question is still referenced by other records and cannot be permanently deleted",
        ) from None


@router.post("/exams/{exam_id}/restore", status_code=200)
def restore_exam(
    exam_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    exam = _exam_or_404(db, exam_id, admin, deleted=True)
    exam.deleted_at = None
    exam.deleted_by = None
    db.commit()
    return {"id": exam.id, "restored": True}


def _purge_exam_with_attempts_policy(db: Session, exam: Exam, admin: User) -> None:
    """Permanently delete an exam.

    Non-supervisory admins cannot purge exams that already have attempts.
    Supervisory admins may purge them: attempt rows (and cascaded answers) are
    removed first so RESTRICT FKs do not block the exam delete.
    """
    has_attempts = (
        db.scalar(select(ExamAttempt.id).where(ExamAttempt.exam_id == exam.id).limit(1)) is not None
    )
    if has_attempts:
        try:
            require_supervisory_admin(db, admin)
        except HTTPException as exc:
            if exc.status_code == 403:
                raise HTTPException(
                    status_code=409,
                    detail="Exam has attempt records and cannot be permanently deleted",
                ) from exc
            raise
        db.execute(delete(ExamAttempt).where(ExamAttempt.exam_id == exam.id))
        db.flush()
    db.delete(exam)


@router.delete("/exams/{exam_id}", status_code=204)
def purge_exam(
    exam_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    exam = _exam_or_404(db, exam_id, admin, deleted=True)
    try:
        _purge_exam_with_attempts_policy(db, exam, admin)
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Exam is still referenced by other records and cannot be deleted",
        ) from None


def assert_question_can_soft_delete(db: Session, question_id: int) -> None:
    """Soft-delete is always allowed for live questions.

    Exam papers keep publish-time ``exam_question_snapshots``; practice sessions
    keep per-slot copies on ``practice_answers``. Soft-delete only hides the
    bank question from future reuse (new practice / new exam paper links).
    Permanent purge remains blocked while historical FKs exist.
    """
    _ = db, question_id


# Soft-delete helpers used by question/exam delete endpoints.
def soft_delete_question(db: Session, question: Question, admin: User, *, commit: bool = True) -> None:
    if question.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Question not found")
    assert_question_can_soft_delete(db, question.id)
    question.deleted_at = _now()
    question.deleted_by = admin.id
    if commit:
        db.commit()


def soft_delete_exam(db: Session, exam: Exam, admin: User, *, commit: bool = True) -> None:
    if exam.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Exam not found")
    exam.deleted_at = _now()
    exam.deleted_by = admin.id
    if commit:
        db.commit()


class BatchIdsIn(BaseModel):
    ids: list[int]


class BatchItemRef(BaseModel):
    item_type: Literal["question", "exam"]
    id: int


class BatchItemsIn(BaseModel):
    items: list[BatchItemRef]


class BatchFailure(BaseModel):
    id: int
    detail: str
    item_type: Literal["question", "exam"] | None = None


class BatchResult(BaseModel):
    succeeded: list[int]
    failed: list[BatchFailure]


def _ensure_batch_size(count: int) -> None:
    if count < 1:
        raise HTTPException(status_code=422, detail="ids required")
    if count > 100:
        raise HTTPException(status_code=422, detail="At most 100 items per batch")


@router.post("/batch-restore", response_model=BatchResult)
def batch_restore(
    payload: BatchItemsIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    _ensure_batch_size(len(payload.items))
    succeeded: list[int] = []
    failed: list[BatchFailure] = []
    for item in payload.items:
        try:
            with db.begin_nested():
                if item.item_type == "question":
                    q = _question_or_404(db, item.id, deleted=True)
                    q.deleted_at = None
                    q.deleted_by = None
                else:
                    exam = _exam_or_404(db, item.id, admin, deleted=True)
                    exam.deleted_at = None
                    exam.deleted_by = None
            succeeded.append(item.id)
        except HTTPException as exc:
            failed.append(
                BatchFailure(id=item.id, item_type=item.item_type, detail=str(exc.detail))
            )
    db.commit()
    return BatchResult(succeeded=succeeded, failed=failed)


@router.post("/batch-purge", response_model=BatchResult)
def batch_purge(
    payload: BatchItemsIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    _ensure_batch_size(len(payload.items))
    succeeded: list[int] = []
    failed: list[BatchFailure] = []
    for item in payload.items:
        try:
            with db.begin_nested():
                if item.item_type == "question":
                    q = _question_or_404(db, item.id, deleted=True)
                    if db.scalar(select(ExamQuestion.id).where(ExamQuestion.question_id == item.id).limit(1)) is not None:
                        raise HTTPException(
                            status_code=409,
                            detail="Question is referenced by an exam snapshot and cannot be permanently deleted; keep it in the recycle bin",
                        )
                    if db.scalar(select(PracticeAnswer.id).where(PracticeAnswer.question_id == item.id).limit(1)) is not None:
                        raise HTTPException(
                            status_code=409,
                            detail="Question is referenced by practice history and cannot be permanently deleted; keep it in the recycle bin",
                        )
                    db.delete(q)
                else:
                    exam = _exam_or_404(db, item.id, admin, deleted=True)
                    _purge_exam_with_attempts_policy(db, exam, admin)
            succeeded.append(item.id)
        except HTTPException as exc:
            failed.append(
                BatchFailure(id=item.id, item_type=item.item_type, detail=str(exc.detail))
            )
        except IntegrityError:
            failed.append(
                BatchFailure(
                    id=item.id,
                    item_type=item.item_type,
                    detail="Still referenced by other records and cannot be deleted",
                )
            )
    db.commit()
    return BatchResult(succeeded=succeeded, failed=failed)

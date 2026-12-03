"""Manual grading for SHORT_ANSWER (and deferred PROGRAMMING) answers."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .attempt_models import AttemptAnswer, ExamAttempt
from .attempt_routes import load_exam_content, result_payload
from .db import get_db
from .exam_models import Exam, ExamQuestion, ExamQuestionSnapshot
from .exam_runtime import compute_runtime_status
from .models import User
from .question_models import Question
from .security import require_admin
from .short_answer_suggest import suggest_short_answer_score

router = APIRouter(tags=["manual-grading"])

MANUAL_TYPES = {"SHORT_ANSWER", "PROGRAMMING"}


class GradeIn(BaseModel):
    attempt_id: int = Field(ge=1)
    exam_question_id: int = Field(ge=1)
    earned_score: int = Field(ge=0)
    grader_comment: str | None = Field(default=None, max_length=2000)


class GradingQueueItem(BaseModel):
    exam_id: int
    title: str
    runtime_status: str
    scores_published: bool
    pending_answer_count: int
    pending_attempt_count: int
    can_publish: bool


class GradingQueueOut(BaseModel):
    items: list[GradingQueueItem]
    total: int


def _manual_link_ids_for_exam(db: Session, exam_id: int) -> list[int]:
    """Exam question link ids that need manual grading (prefer snapshot type)."""
    links = db.scalars(
        select(ExamQuestion).where(ExamQuestion.exam_id == exam_id)
    ).all()
    if not links:
        return []
    snap_by_link = {
        s.exam_question_id: s
        for s in db.scalars(
            select(ExamQuestionSnapshot).where(
                ExamQuestionSnapshot.exam_question_id.in_({link.id for link in links})
            )
        ).all()
    }
    questions = {
        q.id: q
        for q in db.scalars(
            select(Question).where(Question.id.in_({link.question_id for link in links}))
        ).all()
    }
    manual_ids: list[int] = []
    for link in links:
        snap = snap_by_link.get(link.id)
        qtype = snap.type if snap is not None else questions[link.question_id].type
        if qtype in MANUAL_TYPES:
            manual_ids.append(link.id)
    return manual_ids


def _pending_counts(
    db: Session, exam_id: int, manual_link_ids: list[int]
) -> tuple[int, int]:
    if not manual_link_ids:
        return 0, 0
    attempt_ids = list(
        db.scalars(
            select(ExamAttempt.id).where(
                ExamAttempt.exam_id == exam_id,
                ExamAttempt.status.in_(("SUBMITTED", "TIMED_OUT")),
            )
        ).all()
    )
    if not attempt_ids:
        return 0, 0
    pending_answer_count = db.scalar(
        select(func.count())
        .select_from(AttemptAnswer)
        .where(
            AttemptAnswer.attempt_id.in_(attempt_ids),
            AttemptAnswer.exam_question_id.in_(manual_link_ids),
            AttemptAnswer.earned_score.is_(None),
        )
    ) or 0
    pending_attempt_count = db.scalar(
        select(func.count(func.distinct(AttemptAnswer.attempt_id))).where(
            AttemptAnswer.attempt_id.in_(attempt_ids),
            AttemptAnswer.exam_question_id.in_(manual_link_ids),
            AttemptAnswer.earned_score.is_(None),
        )
    ) or 0
    return int(pending_answer_count), int(pending_attempt_count)


@router.get("/admin/grading/queue", response_model=GradingQueueOut)
def list_grading_queue(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Org-wide list of published exams that still need manual grading (or are ready to publish)."""
    exams = db.scalars(
        select(Exam)
        .where(
            Exam.org_id == admin.org_id,
            Exam.deleted_at.is_(None),
            Exam.status == "PUBLISHED",
        )
        .order_by(Exam.id.desc())
    ).all()
    now = datetime.now(timezone.utc)
    items: list[GradingQueueItem] = []
    for exam in exams:
        manual_ids = _manual_link_ids_for_exam(db, exam.id)
        pending_answers, pending_attempts = _pending_counts(db, exam.id, manual_ids)
        runtime = compute_runtime_status(exam, now)
        scores_published = bool(exam.scores_published)
        can_publish = pending_answers == 0 and not scores_published
        if pending_answers == 0 and scores_published:
            continue
        if pending_answers == 0 and can_publish:
            has_final = db.scalar(
                select(func.count())
                .select_from(ExamAttempt)
                .where(
                    ExamAttempt.exam_id == exam.id,
                    ExamAttempt.status.in_(("SUBMITTED", "TIMED_OUT")),
                )
            ) or 0
            if not has_final:
                continue
        if pending_answers == 0 and not can_publish:
            continue
        items.append(
            GradingQueueItem(
                exam_id=exam.id,
                title=exam.title,
                runtime_status=runtime,
                scores_published=scores_published,
                pending_answer_count=pending_answers,
                pending_attempt_count=pending_attempts,
                can_publish=can_publish,
            )
        )
    return GradingQueueOut(items=items, total=len(items))


def recompute_attempt_total(db: Session, attempt: ExamAttempt) -> None:
    from .grade_projection import safe_upsert_student_exam_grade

    answers = db.scalars(
        select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt.id)
    ).all()
    total = 0
    for item in answers:
        if item.earned_score is not None:
            total += item.earned_score
    attempt.total_score = total
    if attempt.status in ("SUBMITTED", "TIMED_OUT"):
        safe_upsert_student_exam_grade(db, attempt)


@router.get("/admin/exams/{exam_id}/grading")
def list_pending_grading(
    exam_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    exam = db.get(Exam, exam_id)
    if exam is None or exam.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="Exam not found")

    rows, snapshots = load_exam_content(db, exam_id)
    manual_link_ids = set()
    meta = {}
    for link, question in rows:
        snapshot = snapshots.get(link.id)
        qtype = snapshot.type if snapshot else question.type
        if qtype in MANUAL_TYPES:
            manual_link_ids.add(link.id)
            meta[link.id] = {
                "exam_question_id": link.id,
                "position": link.position,
                "score": link.score,
                "type": qtype,
                "title": snapshot.title if snapshot else question.title,
                "reference_answer": snapshot.answer if snapshot else question.answer,
                "qa_rubrics": (
                    snapshot.qa_rubrics if snapshot else getattr(question, "qa_rubrics", None)
                ),
            }

    if not manual_link_ids:
        return {"exam_id": exam_id, "items": [], "total": 0}

    attempts = db.scalars(
        select(ExamAttempt).where(
            ExamAttempt.exam_id == exam_id,
            ExamAttempt.status.in_(("SUBMITTED", "TIMED_OUT")),
        )
    ).all()
    attempt_by_id = {item.id: item for item in attempts}
    users = {
        user.id: user.username
        for user in db.scalars(
            select(User).where(User.id.in_({a.user_id for a in attempts} or {-1}))
        ).all()
    }

    answers = db.scalars(
        select(AttemptAnswer).where(
            AttemptAnswer.attempt_id.in_({a.id for a in attempts} or {-1}),
            AttemptAnswer.exam_question_id.in_(manual_link_ids),
        )
    ).all()

    items = []
    for answer in answers:
        # Skip already scored rows (manual or Judge0 auto-grade). Admins can
        # still override via POST /admin/grading when needed.
        if answer.earned_score is not None:
            continue
        attempt = attempt_by_id[answer.attempt_id]
        info = meta[answer.exam_question_id]
        suggestion = None
        if info.get("type") == "SHORT_ANSWER":
            suggestion = suggest_short_answer_score(
                student_answer=answer.answer,
                reference_answer=info.get("reference_answer"),
                qa_rubrics=info.get("qa_rubrics"),
                max_score=int(info.get("score") or 0),
            )
        items.append(
            {
                **info,
                "attempt_id": attempt.id,
                "user_id": attempt.user_id,
                "username": users.get(attempt.user_id),
                "student_answer": answer.answer,
                "earned_score": answer.earned_score,
                "grader_comment": answer.grader_comment,
                "score_suggestion": suggestion,
            }
        )
    items.sort(key=lambda row: (row["attempt_id"], row["position"]))
    return {"exam_id": exam_id, "items": items, "total": len(items)}


@router.post("/admin/grading")
def submit_manual_grade(
    payload: GradeIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    attempt = db.get(ExamAttempt, payload.attempt_id)
    if attempt is None:
        raise HTTPException(status_code=404, detail="Attempt not found")
    exam = db.get(Exam, attempt.exam_id)
    if exam is None or exam.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="Attempt not found")
    if attempt.status == "IN_PROGRESS":
        raise HTTPException(status_code=409, detail="Cannot grade an in-progress attempt")

    link = db.get(ExamQuestion, payload.exam_question_id)
    if link is None or link.exam_id != attempt.exam_id:
        raise HTTPException(status_code=404, detail="Question is not in this exam")
    if payload.earned_score > link.score:
        raise HTTPException(
            status_code=422,
            detail=f"earned_score cannot exceed question score ({link.score})",
        )

    rows, snapshots = load_exam_content(db, exam.id)
    qtype = None
    for exam_link, question in rows:
        if exam_link.id == link.id:
            snapshot = snapshots.get(link.id)
            qtype = snapshot.type if snapshot else question.type
            break
    if qtype not in MANUAL_TYPES:
        raise HTTPException(status_code=422, detail="Question type is auto-graded")

    item = db.scalar(
        select(AttemptAnswer).where(
            AttemptAnswer.attempt_id == attempt.id,
            AttemptAnswer.exam_question_id == link.id,
        )
    )
    if item is None:
        item = AttemptAnswer(
            attempt_id=attempt.id,
            exam_question_id=link.id,
            answer=None,
        )
        db.add(item)

    item.earned_score = payload.earned_score
    item.is_correct = payload.earned_score >= link.score
    item.grader_comment = payload.grader_comment
    item.graded_by = admin.id
    item.graded_at = datetime.now(timezone.utc)
    recompute_attempt_total(db, attempt)
    db.commit()
    db.refresh(attempt)
    return result_payload(db, attempt)

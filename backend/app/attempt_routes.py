"""Student exam attempt APIs."""

from datetime import datetime, timedelta, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .attempt_models import ExamAttempt, AttemptAnswer
from .attempt_schemas import (
    AnswerIn,
    AnswerOut,
    AttemptDetail,
    AttemptOut,
    ExamAttemptAdminPage,
    MyAttemptPage,
    ProgrammingJudgeOut,
    ResultAnswer,
    ResultOut,
)
from .db import get_db
from .archive import student_can_view_paper
from .exam_access import assert_can_enter_exam
from .exam_models import Exam, ExamQuestion, ExamQuestionSnapshot
from .models import User
from .question_models import Question
from .security import current_user, require_admin

router = APIRouter(tags=["exam-attempts"])


def _as_aware(value: datetime) -> datetime:
    """Coerce a stored timestamp to tz-aware (assume UTC when naive).

    PostgreSQL `timestamptz` round-trips as aware, but other drivers
    (e.g. SQLite in ad-hoc scripts) may return naive datetimes. Comparing
    a naive `started_at` against an aware `now()` raises TypeError and
    would surface as a 500 in the middle of an exam, so normalise here.
    """
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def attempt_out(attempt: ExamAttempt) -> dict:
    """Serialise an attempt together with the authoritative server clock.

    The browser clock cannot be trusted for countdowns (drifted VM clocks,
    unsynced devices), so every attempt payload carries `server_now`. The
    frontend derives `offset = server_now - Date.now()` once and runs the
    countdown on the server clock from then on.
    """
    return {
        "id": attempt.id,
        "exam_id": attempt.exam_id,
        "status": attempt.status,
        "started_at": attempt.started_at,
        "submitted_at": attempt.submitted_at,
        "total_score": attempt.total_score,
        "max_score": attempt.max_score,
        "server_now": datetime.now(timezone.utc),
        "focus_leave_count": int(getattr(attempt, "focus_leave_count", 0) or 0),
        "last_focus_left_at": getattr(attempt, "last_focus_left_at", None),
    }


def get_owned_attempt(
    db: Session, attempt_id: int, user: User
) -> ExamAttempt:
    attempt = db.get(ExamAttempt, attempt_id)

    # Avoid disclosing whether another user's attempt exists.
    if attempt is None or (
        attempt.user_id != user.id and user.role != "admin"
    ):
        raise HTTPException(status_code=404, detail="Attempt not found")

    return attempt


def ensure_owner(attempt: ExamAttempt, user: User) -> None:
    """Only the student who owns the attempt may mutate it.

    Admins may *view* any attempt (grading book) but must never write
    answers or submit on a student's behalf.
    """
    if attempt.user_id != user.id:
        raise HTTPException(status_code=404, detail="Attempt not found")


def ensure_in_progress(attempt: ExamAttempt) -> None:
    if attempt.status != "IN_PROGRESS":
        raise HTTPException(
            status_code=409,
            detail="This attempt is no longer accepting answers",
        )


def check_deadline(
    db: Session, attempt: ExamAttempt, exam: Exam
) -> None:
    now = datetime.now(timezone.utc)
    deadline = _as_aware(attempt.started_at) + timedelta(
        minutes=exam.duration_minutes
    )

    if now >= deadline:
        finalize_attempt(db, attempt, timed_out=True)
        raise HTTPException(
            status_code=409,
            detail="Time is up; this attempt has been closed",
        )


def grade_answer(question_type: str, expected: Any, submitted: Any):
    """Return (earned fully correct, is_correct).

    PROGRAMMING is graded via Judge0 in grade_and_save; SHORT_ANSWER stays manual.
    """

    if question_type in ("PROGRAMMING", "SHORT_ANSWER"):
        return None, None

    if question_type == "SINGLE_CHOICE":
        correct = (
            isinstance(expected, str)
            and isinstance(submitted, str)
            and expected.strip().casefold()
            == submitted.strip().casefold()
        )

    elif question_type == "MULTIPLE_CHOICE":
        correct = (
            isinstance(expected, list)
            and isinstance(submitted, list)
            and all(isinstance(x, str) for x in expected + submitted)
            and {x.strip().casefold() for x in expected}
            == {x.strip().casefold() for x in submitted}
        )

    elif question_type == "TRUE_FALSE":
        correct = (
            isinstance(expected, bool)
            and isinstance(submitted, bool)
            and expected == submitted
        )

    elif question_type == "FILL_BLANK":
        accepted = expected if isinstance(expected, list) else [expected]
        correct = (
            isinstance(submitted, str)
            and any(
                isinstance(item, str)
                and item.strip().casefold()
                == submitted.strip().casefold()
                for item in accepted
            )
        )

    else:
        correct = False

    return correct, correct


def load_exam_content(db: Session, exam_id: int):
    """Load exam content, preferring the immutable publish-time snapshot."""
    rows = db.execute(
        select(ExamQuestion, Question)
        .outerjoin(Question, Question.id == ExamQuestion.question_id)
        .where(ExamQuestion.exam_id == exam_id)
        .order_by(ExamQuestion.position)
    ).all()
    link_ids = [link.id for link, _ in rows]
    snapshots = db.scalars(
        select(ExamQuestionSnapshot).where(ExamQuestionSnapshot.exam_question_id.in_(link_ids))
    ).all() if link_ids else []
    snapshot_by_link = {snapshot.exam_question_id: snapshot for snapshot in snapshots}
    return rows, snapshot_by_link


def grade_and_save(db: Session, attempt: ExamAttempt) -> int:
    """Grade every exam question and persist the per-question rows.

    Missing answers are materialised as unanswered rows so the result
    always covers the full paper. Programming uses Judge0 when enabled;
    failures degrade to pending manual grading. Returns the scored total.
    """
    from .programming_judge import judge_exam_programming

    rows, snapshots = load_exam_content(db, attempt.exam_id)

    saved = db.scalars(
        select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt.id)
    ).all()
    saved_by_question = {item.exam_question_id: item for item in saved}

    total_score = 0
    for link, question in rows:
        item = saved_by_question.get(link.id)
        if item is None:
            item = AttemptAnswer(
                attempt_id=attempt.id,
                exam_question_id=link.id,
                answer=None,
            )
            db.add(item)
            saved_by_question[link.id] = item

        snapshot = snapshots.get(link.id)
        question_type = snapshot.type if snapshot else question.type
        expected = snapshot.answer if snapshot else question.answer
        earned, correct = grade_answer(question_type, expected, item.answer)
        if question_type == "SHORT_ANSWER":
            # Manual grading. Keep prior scores when re-finalizing.
            if item.graded_at is None:
                item.earned_score = None
                item.is_correct = None
            elif item.earned_score is not None:
                total_score += item.earned_score
        elif question_type == "PROGRAMMING":
            # Never overwrite an admin's manual grade.
            if item.graded_at is not None and item.earned_score is not None:
                total_score += item.earned_score
            else:
                programming = snapshot.programming if snapshot else None
                auto_score, auto_correct, detail = judge_exam_programming(
                    submitted=item.answer,
                    programming_snapshot=programming,
                    paper_score=link.score,
                )
                item.judge_detail = detail
                if auto_score is None:
                    item.earned_score = None
                    item.is_correct = None
                else:
                    item.earned_score = auto_score
                    item.is_correct = auto_correct
                    total_score += auto_score
        else:
            item.earned_score = link.score if correct else 0
            item.is_correct = correct
            total_score += item.earned_score
    return total_score


def finalize_attempt(db: Session, attempt: ExamAttempt, timed_out: bool) -> None:
    """Close an attempt: stamp, grade and persist in one transaction.

    Shared by explicit submit and deadline expiry so a timed-out paper
    still receives its objective score instead of a bare status flip.
    """
    from .grade_projection import safe_upsert_student_exam_grade

    attempt.status = "TIMED_OUT" if timed_out else "SUBMITTED"
    attempt.submitted_at = datetime.now(timezone.utc)
    attempt.total_score = grade_and_save(db, attempt)
    db.flush()
    safe_upsert_student_exam_grade(db, attempt)
    db.commit()
    db.refresh(attempt)


def result_payload(
    db: Session, attempt: ExamAttempt
) -> dict:
    from .programming_judge import public_judge_detail

    rows, snapshots = load_exam_content(db, attempt.exam_id)

    saved = db.scalars(
        select(AttemptAnswer).where(
            AttemptAnswer.attempt_id == attempt.id
        )
    ).all()
    saved_by_question = {
        item.exam_question_id: item for item in saved
    }

    answers = []
    for link, question in rows:
        item = saved_by_question.get(link.id)
        snapshot = snapshots.get(link.id)
        title = snapshot.title if snapshot else question.title
        question_type = snapshot.type if snapshot else question.type
        answers.append(
            {
                "exam_question_id": link.id,
                "position": link.position,
                "title": title,
                "type": question_type,
                "answer": item.answer if item else None,
                "earned_score": item.earned_score if item else None,
                "is_correct": item.is_correct if item else None,
                "grader_comment": item.grader_comment if item else None,
                "judge_detail": (
                    public_judge_detail(item.judge_detail)
                    if item and question_type == "PROGRAMMING"
                    else None
                ),
                "needs_manual_grading": (
                    (
                        question_type == "SHORT_ANSWER"
                        and (item is None or item.graded_at is None)
                    )
                    or (
                        question_type == "PROGRAMMING"
                        and (item is None or item.earned_score is None)
                    )
                ),
            }
        )

    return {
        "attempt_id": attempt.id,
        "exam_id": attempt.exam_id,
        "status": attempt.status,
        "total_score": attempt.total_score,
        "max_score": attempt.max_score,
        "submitted_at": attempt.submitted_at,
        "answers": answers,
    }


@router.post(
    "/exams/{exam_id}/attempts",
    response_model=AttemptOut,
    status_code=201,
)
def start_attempt(
    exam_id: int,
    response: Response,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    if user.role == "admin":
        raise HTTPException(
            status_code=403,
            detail="Only students can start an exam attempt",
        )

    exam = db.get(Exam, exam_id)
    if exam is None or exam.status != "PUBLISHED" or exam.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Exam not found")
    assert_can_enter_exam(db, exam, user)

    links = db.scalars(
        select(ExamQuestion).where(ExamQuestion.exam_id == exam_id)
    ).all()

    if not links:
        raise HTTPException(
            status_code=409,
            detail="This exam has no questions",
        )

    # One attempt per student per exam: resume an unfinished paper instead
    # of piling up parallel attempts, and refuse a brand-new attempt once
    # the student has already submitted (or timed out).
    existing = db.scalar(
        select(ExamAttempt)
        .where(
            ExamAttempt.exam_id == exam.id,
            ExamAttempt.user_id == user.id,
        )
        .order_by(ExamAttempt.id.desc())
    )
    if existing is not None:
        if existing.status == "IN_PROGRESS":
            response.status_code = 200
            return attempt_out(existing)
        raise HTTPException(
            status_code=409,
            detail="You have already submitted this exam; each student may attempt an exam only once",
        )

    attempt = ExamAttempt(
        exam_id=exam.id,
        user_id=user.id,
        status="IN_PROGRESS",
        max_score=sum(link.score for link in links),
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return attempt_out(attempt)


@router.get(
    "/attempts/mine",
    response_model=MyAttemptPage,
)
def list_my_attempts(
    exam_id: int | None = Query(default=None, ge=1),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """Paginated history of the current student's own attempts.

    This is the missing "my papers" entry point: without it a student who
    leaves the result page has no way back to a submitted paper.
    """
    stmt = select(ExamAttempt).where(ExamAttempt.user_id == user.id)
    if exam_id is not None:
        stmt = stmt.where(ExamAttempt.exam_id == exam_id)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(ExamAttempt.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    exam_ids = {item.exam_id for item in rows}
    exams = {
        exam.id: exam
        for exam in db.scalars(select(Exam).where(Exam.id.in_(exam_ids))).all()
    } if exam_ids else {}
    items = []
    for item in rows:
        exam = exams.get(item.exam_id)
        published = bool(getattr(exam, "scores_published", True)) if exam else True
        items.append(
            {
                "id": item.id,
                "exam_id": item.exam_id,
                "user_id": item.user_id,
                "username": user.username,
                "status": item.status,
                "started_at": item.started_at,
                "submitted_at": item.submitted_at,
                "total_score": item.total_score if published else None,
                "max_score": item.max_score if published else None,
                "scores_published": published,
                "scores_pending": not published and item.status != "IN_PROGRESS",
            }
        )
    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get(
    "/exams/{exam_id}/attempts",
    response_model=ExamAttemptAdminPage,
)
def list_exam_attempts(
    exam_id: int,
    status: str | None = Query(default=None, pattern="^(IN_PROGRESS|SUBMITTED|TIMED_OUT)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Admin view of every attempt submitted for one exam (the grading book).

    Without this endpoint an admin can only open an attempt by guessing its
    id, which is why submitted papers were effectively invisible.
    """
    exam = db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Exam not found")

    stmt = (
        select(ExamAttempt, User.username)
        .join(User, User.id == ExamAttempt.user_id)
        .where(ExamAttempt.exam_id == exam_id)
    )
    if status is not None:
        stmt = stmt.where(ExamAttempt.status == status)

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.execute(
        stmt.order_by(ExamAttempt.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    return {
        "exam_id": exam_id,
        "items": [
            {
                "id": item.id,
                "exam_id": item.exam_id,
                "user_id": item.user_id,
                "username": username,
                "status": item.status,
                "started_at": item.started_at,
                "submitted_at": item.submitted_at,
                "total_score": item.total_score,
                "max_score": item.max_score,
                "focus_leave_count": int(getattr(item, "focus_leave_count", 0) or 0),
            }
            for item, username in rows
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


def _log_behavior(
    db: Session,
    *,
    attempt: ExamAttempt,
    event_type: str,
    payload: dict | None = None,
) -> None:
    from .exam_models import ExamBehaviorEvent

    db.add(
        ExamBehaviorEvent(
            attempt_id=attempt.id,
            user_id=attempt.user_id,
            exam_id=attempt.exam_id,
            event_type=event_type,
            payload=payload,
        )
    )


@router.post("/attempts/{attempt_id}/focus-leave")
def report_focus_leave(
    attempt_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """Count focus-leave; force-submit when exam.focus_leave_limit is reached."""
    attempt = get_owned_attempt(db, attempt_id, user)
    ensure_owner(attempt, user)
    ensure_in_progress(attempt)
    now = datetime.now(timezone.utc)
    attempt.focus_leave_count = int(attempt.focus_leave_count or 0) + 1
    attempt.last_focus_left_at = now
    _log_behavior(
        db,
        attempt=attempt,
        event_type="FOCUS_LEAVE",
        payload={"focus_leave_count": attempt.focus_leave_count},
    )

    exam = db.get(Exam, attempt.exam_id)
    limit = getattr(exam, "focus_leave_limit", None) if exam else None
    forced = False
    if limit is not None and int(limit) > 0 and attempt.focus_leave_count >= int(limit):
        _log_behavior(
            db,
            attempt=attempt,
            event_type="FORCE_SUBMIT",
            payload={"reason": "focus_leave_limit", "limit": int(limit)},
        )
        # finalize_attempt commits; ensure behavior rows are flushed first.
        db.flush()
        finalize_attempt(db, attempt, timed_out=True)
        forced = True
    else:
        db.commit()
        db.refresh(attempt)

    return {
        "attempt_id": attempt.id,
        "focus_leave_count": attempt.focus_leave_count,
        "last_focus_left_at": attempt.last_focus_left_at,
        "forced": forced,
    }


@router.get("/attempts/{attempt_id}/broadcasts")
def list_attempt_broadcasts(
    attempt_id: int,
    after_id: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    from .exam_models import ExamBroadcast

    attempt = get_owned_attempt(db, attempt_id, user)
    ensure_owner(attempt, user)
    rows = db.scalars(
        select(ExamBroadcast)
        .where(
            ExamBroadcast.exam_id == attempt.exam_id,
            ExamBroadcast.id > after_id,
        )
        .order_by(ExamBroadcast.id.asc())
        .limit(50)
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "exam_id": row.exam_id,
                "body": row.body,
                "created_at": row.created_at,
                "created_by": row.created_by,
            }
            for row in rows
        ]
    }


@router.get("/admin/attempts/{attempt_id}/behavior-events")
def list_attempt_behavior_events(
    attempt_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    from .exam_models import ExamBehaviorEvent

    attempt = db.get(ExamAttempt, attempt_id)
    if attempt is None:
        raise HTTPException(status_code=404, detail="Attempt not found")
    exam = db.get(Exam, attempt.exam_id)
    if exam is None or exam.org_id != admin.org_id or exam.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Attempt not found")
    rows = db.scalars(
        select(ExamBehaviorEvent)
        .where(ExamBehaviorEvent.attempt_id == attempt.id)
        .order_by(ExamBehaviorEvent.id.asc())
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "attempt_id": row.attempt_id,
                "user_id": row.user_id,
                "exam_id": row.exam_id,
                "event_type": row.event_type,
                "payload": row.payload,
                "created_at": row.created_at,
            }
            for row in rows
        ]
    }


@router.post("/admin/exams/{exam_id}/broadcasts")
def create_exam_broadcast(
    exam_id: int,
    payload: dict,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    from .exam_models import ExamBroadcast

    exam = db.get(Exam, exam_id)
    if exam is None or exam.org_id != admin.org_id or exam.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Exam not found")
    if exam.status != "PUBLISHED":
        raise HTTPException(status_code=409, detail="Only published exams can broadcast")
    body = str((payload or {}).get("body") or "").strip()
    if not body:
        raise HTTPException(status_code=422, detail="body is required")
    if len(body) > 2000:
        raise HTTPException(status_code=422, detail="body too long")
    row = ExamBroadcast(
        exam_id=exam.id,
        org_id=exam.org_id,
        body=body,
        created_by=admin.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return {
        "id": row.id,
        "exam_id": row.exam_id,
        "body": row.body,
        "created_at": row.created_at,
        "created_by": row.created_by,
    }


@router.get("/admin/exams/{exam_id}/broadcasts")
def list_exam_broadcasts(
    exam_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    from .exam_models import ExamBroadcast

    exam = db.get(Exam, exam_id)
    if exam is None or exam.org_id != admin.org_id or exam.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Exam not found")
    rows = db.scalars(
        select(ExamBroadcast)
        .where(ExamBroadcast.exam_id == exam.id)
        .order_by(ExamBroadcast.id.desc())
        .limit(100)
    ).all()
    return {
        "items": [
            {
                "id": row.id,
                "exam_id": row.exam_id,
                "body": row.body,
                "created_at": row.created_at,
                "created_by": row.created_by,
            }
            for row in rows
        ]
    }


@router.post(
    "/admin/attempts/{attempt_id}/force-submit",
    response_model=ResultOut,
)
def admin_force_submit(
    attempt_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Admin closes an in-progress attempt (timed-out finalize + grade)."""
    attempt = db.get(ExamAttempt, attempt_id)
    if attempt is None:
        raise HTTPException(status_code=404, detail="Attempt not found")
    exam = db.get(Exam, attempt.exam_id)
    if exam is None or exam.org_id != admin.org_id or exam.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Attempt not found")
    if attempt.status != "IN_PROGRESS":
        raise HTTPException(status_code=409, detail="Attempt is already finalized")
    finalize_attempt(db, attempt, timed_out=True)
    return result_payload(db, attempt)


@router.get(
    "/attempts/{attempt_id}",
    response_model=AttemptDetail,
)
def get_attempt(
    attempt_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    from .programming_judge import public_judge_detail

    attempt = get_owned_attempt(db, attempt_id, user)
    saved = db.scalars(
        select(AttemptAnswer)
        .where(AttemptAnswer.attempt_id == attempt.id)
        .order_by(AttemptAnswer.id)
    ).all()

    return {
        "attempt": attempt_out(attempt),
        "answers": [
            {
                "exam_question_id": item.exam_question_id,
                "answer": item.answer,
                "earned_score": item.earned_score,
                "is_correct": item.is_correct,
                "judge_detail": public_judge_detail(item.judge_detail)
                if item.judge_detail
                else None,
            }
            for item in saved
        ],
    }


@router.put(
    "/attempts/{attempt_id}/answers",
    response_model=AnswerOut,
)
def save_answer(
    attempt_id: int,
    payload: AnswerIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    attempt = get_owned_attempt(db, attempt_id, user)
    ensure_owner(attempt, user)
    ensure_in_progress(attempt)

    exam = db.get(Exam, attempt.exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Exam not found")

    check_deadline(db, attempt, exam)

    link = db.get(ExamQuestion, payload.exam_question_id)
    if link is None or link.exam_id != attempt.exam_id:
        raise HTTPException(
            status_code=404,
            detail="Question is not in this exam",
        )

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
            answer=payload.answer,
        )
        db.add(item)
    else:
        item.answer = payload.answer

    # Editing clears mid-exam submit scores; final submit re-grades all programming.
    item.earned_score = None
    item.is_correct = None
    item.judge_detail = None

    db.commit()
    db.refresh(item)

    return {
        "exam_question_id": item.exam_question_id,
        "answer": item.answer,
        "earned_score": item.earned_score,
        "is_correct": item.is_correct,
        "judge_detail": None,
    }


def _programming_link_and_snapshot(
    db: Session, attempt: ExamAttempt, exam_question_id: int
) -> tuple[ExamQuestion, ExamQuestionSnapshot | None]:
    link = db.get(ExamQuestion, exam_question_id)
    if link is None or link.exam_id != attempt.exam_id:
        raise HTTPException(status_code=404, detail="Question is not in this exam")
    snapshot = db.scalar(
        select(ExamQuestionSnapshot).where(
            ExamQuestionSnapshot.exam_question_id == link.id
        )
    )
    question_type = snapshot.type if snapshot else None
    if question_type is None:
        question = db.get(Question, link.question_id) if link.question_id else None
        question_type = question.type if question else None
    if question_type != "PROGRAMMING":
        raise HTTPException(status_code=422, detail="Only programming questions support run/submit")
    return link, snapshot


@router.post(
    "/attempts/{attempt_id}/questions/{exam_question_id}/run",
    response_model=ProgrammingJudgeOut,
)
def run_exam_programming(
    attempt_id: int,
    exam_question_id: int,
    payload: AnswerIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """Run public sample cases only; does not update earned score."""
    from .judge0_limiter import check_user_judge_rate
    from .programming_judge import (
        judge_exam_programming_public_only,
        public_judge_detail,
    )

    attempt = get_owned_attempt(db, attempt_id, user)
    ensure_owner(attempt, user)
    ensure_in_progress(attempt)
    exam = db.get(Exam, attempt.exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Exam not found")
    check_deadline(db, attempt, exam)
    if payload.exam_question_id != exam_question_id:
        raise HTTPException(status_code=422, detail="exam_question_id mismatch")

    check_user_judge_rate(user.id)
    link, snapshot = _programming_link_and_snapshot(db, attempt, exam_question_id)
    programming = snapshot.programming if snapshot else None
    is_correct, detail = judge_exam_programming_public_only(
        submitted=payload.answer,
        programming_snapshot=programming,
    )

    # Persist draft code without clearing/overwriting a prior mid-exam submit score
    # unless this is the first save — keep answer in sync for final submit.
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
            answer=payload.answer,
        )
        db.add(item)
    else:
        item.answer = payload.answer
    db.commit()

    return {
        "exam_question_id": link.id,
        "kind": "RUN",
        "is_correct": is_correct,
        "earned_score": None,
        "judge_detail": public_judge_detail(detail),
        "message": detail.get("message") if isinstance(detail, dict) else None,
    }


@router.post(
    "/attempts/{attempt_id}/questions/{exam_question_id}/submit",
    response_model=ProgrammingJudgeOut,
)
def submit_exam_programming(
    attempt_id: int,
    exam_question_id: int,
    payload: AnswerIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """Full-case judge for one programming question; may be overwritten until paper submit."""
    from .judge0_limiter import check_user_judge_rate
    from .programming_judge import judge_exam_programming, public_judge_detail

    attempt = get_owned_attempt(db, attempt_id, user)
    ensure_owner(attempt, user)
    ensure_in_progress(attempt)
    exam = db.get(Exam, attempt.exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Exam not found")
    check_deadline(db, attempt, exam)
    if payload.exam_question_id != exam_question_id:
        raise HTTPException(status_code=422, detail="exam_question_id mismatch")

    check_user_judge_rate(user.id)
    link, snapshot = _programming_link_and_snapshot(db, attempt, exam_question_id)
    programming = snapshot.programming if snapshot else None
    earned, is_correct, detail = judge_exam_programming(
        submitted=payload.answer,
        programming_snapshot=programming,
        paper_score=link.score,
    )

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
            answer=payload.answer,
        )
        db.add(item)
    else:
        item.answer = payload.answer
    item.judge_detail = detail
    item.earned_score = earned
    item.is_correct = is_correct
    db.commit()
    db.refresh(item)

    return {
        "exam_question_id": link.id,
        "kind": "SUBMIT",
        "is_correct": is_correct,
        "earned_score": earned,
        "judge_detail": public_judge_detail(detail),
        "message": detail.get("message") if isinstance(detail, dict) else None,
    }


@router.post(
    "/attempts/{attempt_id}/submit",
    response_model=ResultOut,
)
def submit_attempt(
    attempt_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    attempt = get_owned_attempt(db, attempt_id, user)
    ensure_owner(attempt, user)
    ensure_in_progress(attempt)

    exam = db.get(Exam, attempt.exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Exam not found")

    now = datetime.now(timezone.utc)
    deadline = _as_aware(attempt.started_at) + timedelta(
        minutes=exam.duration_minutes
    )
    finalize_attempt(db, attempt, timed_out=now >= deadline)
    return result_payload(db, attempt)


@router.get(
    "/attempts/{attempt_id}/result",
    response_model=ResultOut,
)
def get_attempt_result(
    attempt_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    attempt = get_owned_attempt(db, attempt_id, user)

    if attempt.status == "IN_PROGRESS":
        raise HTTPException(
            status_code=409,
            detail="Submit the attempt before viewing the result",
        )

    exam = db.get(Exam, attempt.exam_id)
    scores_published = bool(getattr(exam, "scores_published", True)) if exam else True
    if user.role != "admin" and exam is not None and not scores_published:
        return {
            "attempt_id": attempt.id,
            "exam_id": attempt.exam_id,
            "status": attempt.status,
            "total_score": None,
            "max_score": None,
            "submitted_at": attempt.submitted_at,
            "answers": [],
            "paper_visible": False,
            "archive_status": getattr(exam, "archive_status", "ACTIVE"),
            "scores_published": False,
            "scores_pending": True,
        }
    if (
        exam is not None
        and user.role != "admin"
        and getattr(exam, "archive_status", "ACTIVE") == "ARCHIVED"
        and not getattr(exam, "student_paper_visible", True)
    ):
        # Score summary only — no per-question paper content.
        return {
            "attempt_id": attempt.id,
            "exam_id": attempt.exam_id,
            "status": attempt.status,
            "total_score": attempt.total_score,
            "max_score": attempt.max_score,
            "submitted_at": attempt.submitted_at,
            "answers": [],
            "paper_visible": False,
            "archive_status": "ARCHIVED",
            "scores_published": scores_published,
            "scores_pending": False,
        }

    payload = result_payload(db, attempt)
    payload["scores_published"] = scores_published
    payload["scores_pending"] = False
    payload["archive_status"] = getattr(exam, "archive_status", "ACTIVE") if exam else "ACTIVE"
    payload["paper_visible"] = True
    return payload

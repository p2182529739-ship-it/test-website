"""Upsert / sync helpers for student_exam_grades projection rows."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from .attempt_models import AttemptAnswer, ExamAttempt
from .exam_models import Exam, ExamParticipant
from .grade_models import StudentExamGrade
from .models import User
from .org_models import ClassRoom, Student

logger = logging.getLogger(__name__)

MANUAL_TYPES = frozenset({"SHORT_ANSWER", "PROGRAMMING"})


def _class_snapshot(
    db: Session, exam: Exam, user_id: int
) -> tuple[int | None, str | None, str | None, str | None]:
    """Return (class_id, class_name, school_name, major_name)."""
    participant = db.scalar(
        select(ExamParticipant).where(
            ExamParticipant.exam_id == exam.id,
            ExamParticipant.user_id == user_id,
        )
    )
    student = db.scalar(select(Student).where(Student.user_id == user_id))
    room = None
    if participant and participant.class_id:
        room = db.get(ClassRoom, participant.class_id)
    if room is None and student is not None:
        room = db.get(ClassRoom, student.class_id)
    if room is None and student is None:
        return None, None, None, None
    return (
        room.id if room else (student.class_id if student else None),
        room.name if room else None,
        student.school_name if student else None,
        student.major_name if student else None,
    )


def _identity_snapshot(db: Session, user_id: int) -> tuple[int | None, str, str]:
    student = db.scalar(select(Student).where(Student.user_id == user_id))
    if student is not None:
        # Grades keep a denormalized "student_no" column; prefer id_card when 学号 absent.
        code = (student.student_no or student.id_card or student.phone or str(user_id))[:64]
        return student.id, code, student.real_name
    user = db.get(User, user_id)
    username = user.username if user else str(user_id)
    return None, username, username


def _score_breakdown(
    db: Session, attempt: ExamAttempt
) -> tuple[int | None, int | None, int]:
    """Return (objective_score, subjective_score, pending_manual_count)."""
    from .attempt_routes import load_exam_content

    rows, snapshots = load_exam_content(db, attempt.exam_id)
    answers = {
        item.exam_question_id: item
        for item in db.scalars(
            select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt.id)
        ).all()
    }

    objective = 0
    subjective = 0
    has_objective = False
    has_subjective = False
    pending = 0

    for link, question in rows:
        snapshot = snapshots.get(link.id)
        qtype = snapshot.type if snapshot else question.type
        item = answers.get(link.id)

        if qtype in MANUAL_TYPES:
            has_subjective = True
            if item is None or item.earned_score is None or (
                qtype == "SHORT_ANSWER" and item.graded_at is None
            ):
                pending += 1
            elif item.earned_score is not None:
                subjective += item.earned_score
        else:
            has_objective = True
            if item is not None and item.earned_score is not None:
                objective += item.earned_score

    return (
        objective if has_objective else None,
        subjective if has_subjective and pending == 0 else (subjective if has_subjective else None),
        pending,
    )


def compute_scoring_status(
    *,
    pending_manual_count: int,
    scores_published: bool,
) -> str:
    if pending_manual_count > 0:
        return "PENDING_GRADE"
    if scores_published:
        return "PUBLISHED"
    return "GRADED"


def upsert_student_exam_grade(db: Session, attempt: ExamAttempt) -> StudentExamGrade | None:
    """Write or refresh the projection row for a finalized attempt.

    No-op for IN_PROGRESS. Callers should invoke before committing the
    attempt transaction; failures are logged and do not raise by default
    when ``raise_on_error`` is left false via the safe wrapper.
    """
    if attempt.status not in ("SUBMITTED", "TIMED_OUT"):
        return None
    if attempt.submitted_at is None:
        return None

    exam = db.get(Exam, attempt.exam_id)
    if exam is None:
        return None

    student_id, student_no, student_name = _identity_snapshot(db, attempt.user_id)
    class_id, class_name, school_name, major_name = _class_snapshot(
        db, exam, attempt.user_id
    )
    objective, subjective, pending = _score_breakdown(db, attempt)
    scoring_status = compute_scoring_status(
        pending_manual_count=pending,
        scores_published=bool(getattr(exam, "scores_published", False)),
    )

    row = db.scalar(
        select(StudentExamGrade).where(StudentExamGrade.attempt_id == attempt.id)
    )
    if row is None:
        row = db.scalar(
            select(StudentExamGrade).where(
                StudentExamGrade.user_id == attempt.user_id,
                StudentExamGrade.exam_id == attempt.exam_id,
            )
        )

    now = datetime.now(timezone.utc)
    if row is None:
        row = StudentExamGrade(
            org_id=exam.org_id,
            user_id=attempt.user_id,
            student_id=student_id,
            exam_id=attempt.exam_id,
            attempt_id=attempt.id,
            exam_title=(exam.title or "")[:200],
            class_id=class_id,
            class_name=class_name,
            school_name=school_name,
            major_name=major_name,
            student_no=student_no[:64],
            student_name=student_name[:120],
            attempt_status=attempt.status,
            submitted_at=attempt.submitted_at,
            total_score=attempt.total_score,
            max_score=attempt.max_score,
            scoring_status=scoring_status,
            objective_score=objective,
            subjective_score=subjective,
            pending_manual_count=pending,
            remark=None,
            synced_at=now,
        )
        db.add(row)
    else:
        row.org_id = exam.org_id
        row.user_id = attempt.user_id
        row.student_id = student_id
        row.exam_id = attempt.exam_id
        row.attempt_id = attempt.id
        # Keep first snapshot of title/identity unless empty.
        if not row.exam_title:
            row.exam_title = (exam.title or "")[:200]
        if class_id is not None:
            row.class_id = class_id
            row.class_name = class_name
            row.school_name = school_name
            row.major_name = major_name
        row.student_no = student_no[:64]
        row.student_name = student_name[:120]
        row.attempt_status = attempt.status
        row.submitted_at = attempt.submitted_at
        row.total_score = attempt.total_score
        row.max_score = attempt.max_score
        row.scoring_status = scoring_status
        row.objective_score = objective
        row.objective_score = objective
        row.subjective_score = subjective
        row.pending_manual_count = pending
        row.remark = None  # clear ABSENT remark if student later submitted
        row.synced_at = now

    db.flush()
    return row


def safe_upsert_student_exam_grade(db: Session, attempt: ExamAttempt) -> None:
    """Upsert projection; never abort the caller transaction on failure."""
    try:
        with db.begin_nested():
            upsert_student_exam_grade(db, attempt)
    except Exception:
        logger.exception(
            "student_exam_grades upsert failed for attempt_id=%s",
            getattr(attempt, "id", None),
        )


def mark_exam_grades_published(db: Session, exam_id: int) -> int:
    """Flip GRADED rows to PUBLISHED when exam scores are released."""
    result = db.execute(
        update(StudentExamGrade)
        .where(
            StudentExamGrade.exam_id == exam_id,
            StudentExamGrade.scoring_status == "GRADED",
        )
        .values(
            scoring_status="PUBLISHED",
            synced_at=datetime.now(timezone.utc),
        )
    )
    return int(result.rowcount or 0)


def backfill_student_exam_grades(db: Session) -> int:
    """One-shot fill for historical submitted/timed-out attempts."""
    attempts = db.scalars(
        select(ExamAttempt).where(
            ExamAttempt.status.in_(("SUBMITTED", "TIMED_OUT")),
            ExamAttempt.submitted_at.is_not(None),
        )
    ).all()
    count = 0
    for attempt in attempts:
        if upsert_student_exam_grade(db, attempt) is not None:
            count += 1
    return count

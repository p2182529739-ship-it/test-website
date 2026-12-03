"""Reconcile published exam rosters into student_exam_grades (incl. ABSENT).

Scale notes:
- Participants are scanned in id-keyed chunks (default 500).
- Attempts / existing grades for each chunk are loaded in two IN queries.
- ABSENT rows store NULL score (never 0) and attempt_id NULL.
- exams.grades_reconciled_at skips repeat full scans unless force=True.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .attempt_models import ExamAttempt
from .exam_access import as_aware
from .exam_models import Exam, ExamParticipant, ExamQuestion
from .grade_models import StudentExamGrade
from .grade_projection import safe_upsert_student_exam_grade, upsert_student_exam_grade
from .org_models import ClassRoom, Student

logger = logging.getLogger(__name__)

CHUNK_SIZE = 500
ABSENT_REMARK = "未考试"


@dataclass
class ReconcileResult:
    exam_id: int
    participants: int = 0
    upserted_attempts: int = 0
    timed_out: int = 0
    marked_absent: int = 0
    skipped: bool = False


def exam_window_closed(exam: Exam, *, now: datetime | None = None) -> bool:
    clock = now or datetime.now(timezone.utc)
    ends = as_aware(exam.ends_at)
    return ends is not None and clock >= ends


def _exam_max_score(db: Session, exam_id: int) -> int:
    total = db.scalar(
        select(func.coalesce(func.sum(ExamQuestion.score), 0)).where(
            ExamQuestion.exam_id == exam_id
        )
    )
    return int(total or 0)


def _identity_maps(
    db: Session, user_ids: list[int]
) -> tuple[dict[int, Student], dict[int, ClassRoom]]:
    if not user_ids:
        return {}, {}
    students = {
        s.user_id: s
        for s in db.scalars(select(Student).where(Student.user_id.in_(user_ids))).all()
    }
    class_ids = {s.class_id for s in students.values() if s.class_id}
    rooms = {
        c.id: c
        for c in db.scalars(select(ClassRoom).where(ClassRoom.id.in_(class_ids or {-1}))).all()
    }
    return students, rooms


def upsert_absent_grade(
    db: Session,
    *,
    exam: Exam,
    user_id: int,
    class_id: int | None,
    max_score: int,
    student: Student | None,
    room: ClassRoom | None,
    closed_at: datetime,
) -> StudentExamGrade:
    """Insert/refresh an ABSENT projection row. total_score stays NULL."""
    existing = db.scalar(
        select(StudentExamGrade).where(
            StudentExamGrade.user_id == user_id,
            StudentExamGrade.exam_id == exam.id,
        )
    )
    # Never overwrite a real scored attempt with ABSENT.
    if existing is not None and existing.attempt_status in ("SUBMITTED", "TIMED_OUT"):
        return existing

    student_no = (
        (student.student_no or student.id_card or student.phone) if student else str(user_id)
    )[:64]
    student_name = (student.real_name if student else str(user_id))[:120]
    student_id = student.id if student else None

    resolved_class_id = class_id or (student.class_id if student else None)
    resolved_room = room
    if resolved_room is None and resolved_class_id is not None:
        resolved_room = db.get(ClassRoom, resolved_class_id)

    class_name = resolved_room.name if resolved_room else None
    school_name = student.school_name if student else None
    major_name = student.major_name if student else None
    now = datetime.now(timezone.utc)

    if existing is None:
        existing = StudentExamGrade(
            org_id=exam.org_id,
            user_id=user_id,
            student_id=student_id,
            exam_id=exam.id,
            attempt_id=None,
            exam_title=(exam.title or "")[:200],
            class_id=resolved_class_id,
            class_name=class_name,
            school_name=school_name,
            major_name=major_name,
            student_no=student_no,
            student_name=student_name,
            attempt_status="ABSENT",
            submitted_at=closed_at,
            total_score=None,
            max_score=max_score,
            scoring_status="ABSENT",
            objective_score=None,
            subjective_score=None,
            pending_manual_count=0,
            remark=ABSENT_REMARK,
            synced_at=now,
        )
        db.add(existing)
    else:
        existing.attempt_id = None
        existing.attempt_status = "ABSENT"
        existing.scoring_status = "ABSENT"
        existing.total_score = None
        existing.objective_score = None
        existing.subjective_score = None
        existing.pending_manual_count = 0
        existing.remark = ABSENT_REMARK
        existing.submitted_at = closed_at
        existing.max_score = max_score
        existing.exam_title = (exam.title or "")[:200]
        existing.student_id = student_id
        existing.student_no = student_no
        existing.student_name = student_name
        if resolved_class_id is not None:
            existing.class_id = resolved_class_id
            existing.class_name = class_name
            existing.school_name = school_name
            existing.major_name = major_name
        existing.synced_at = now
    db.flush()
    return existing


def _finalize_in_progress(db: Session, attempt: ExamAttempt) -> None:
    """Close an open attempt without committing (caller owns the transaction)."""
    from .attempt_routes import grade_and_save

    attempt.status = "TIMED_OUT"
    attempt.submitted_at = datetime.now(timezone.utc)
    attempt.total_score = grade_and_save(db, attempt)
    db.flush()
    safe_upsert_student_exam_grade(db, attempt)


def reconcile_exam_grades(
    db: Session,
    exam: Exam,
    *,
    force: bool = False,
    chunk_size: int = CHUNK_SIZE,
    only_if_closed: bool = True,
) -> ReconcileResult:
    """Align student_exam_grades with exam_participants after the window closes.

    - Finalized attempts → ensure projection
    - IN_PROGRESS after close → time-out + score + projection
    - No attempt → ABSENT (score NULL, remark 未考试)
    """
    result = ReconcileResult(exam_id=exam.id)
    if exam.status != "PUBLISHED" or exam.deleted_at is not None:
        result.skipped = True
        return result

    now = datetime.now(timezone.utc)
    closed = exam_window_closed(exam, now=now)
    if only_if_closed and not closed and not force:
        result.skipped = True
        return result

    if (
        not force
        and exam.grades_reconciled_at is not None
        and closed
        and as_aware(exam.ends_at) is not None
        and as_aware(exam.grades_reconciled_at) >= as_aware(exam.ends_at)
    ):
        result.skipped = True
        return result

    max_score = _exam_max_score(db, exam.id)
    closed_at = as_aware(exam.ends_at) or now
    after_id = 0

    while True:
        participants = db.scalars(
            select(ExamParticipant)
            .where(
                ExamParticipant.exam_id == exam.id,
                ExamParticipant.id > after_id,
            )
            .order_by(ExamParticipant.id)
            .limit(chunk_size)
        ).all()
        if not participants:
            break

        after_id = participants[-1].id
        result.participants += len(participants)
        user_ids = [p.user_id for p in participants]
        class_by_user = {p.user_id: p.class_id for p in participants}

        attempts = {
            a.user_id: a
            for a in db.scalars(
                select(ExamAttempt).where(
                    ExamAttempt.exam_id == exam.id,
                    ExamAttempt.user_id.in_(user_ids),
                )
            ).all()
        }
        students, rooms = _identity_maps(db, user_ids)

        for user_id in user_ids:
            attempt = attempts.get(user_id)
            if attempt is None:
                student = students.get(user_id)
                class_id = class_by_user.get(user_id)
                room = rooms.get(class_id) if class_id else None
                if room is None and student is not None:
                    room = rooms.get(student.class_id)
                upsert_absent_grade(
                    db,
                    exam=exam,
                    user_id=user_id,
                    class_id=class_id,
                    max_score=max_score,
                    student=student,
                    room=room,
                    closed_at=closed_at,
                )
                result.marked_absent += 1
                continue

            if attempt.status == "IN_PROGRESS" and (closed or force):
                _finalize_in_progress(db, attempt)
                result.timed_out += 1
                result.upserted_attempts += 1
                continue

            if attempt.status in ("SUBMITTED", "TIMED_OUT"):
                if upsert_student_exam_grade(db, attempt) is not None:
                    result.upserted_attempts += 1

        db.flush()

    exam.grades_reconciled_at = now
    db.flush()
    logger.info(
        "reconcile exam_id=%s participants=%s absent=%s timed_out=%s upserted=%s",
        exam.id,
        result.participants,
        result.marked_absent,
        result.timed_out,
        result.upserted_attempts,
    )
    return result


def maybe_reconcile_exam(db: Session, exam_id: int, *, force: bool = False) -> ReconcileResult | None:
    exam = db.get(Exam, exam_id)
    if exam is None:
        return None
    return reconcile_exam_grades(db, exam, force=force)

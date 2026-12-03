"""Admin APIs for student grade archive (student_exam_grades projection)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .attempt_models import AttemptAnswer, ExamAttempt
from .attempt_routes import load_exam_content
from .db import get_db
from .exam_models import Exam
from .grade_models import StudentExamGrade
from .models import User
from .security import require_admin

router = APIRouter(tags=["student-grades"])


class StudentGradeItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    exam_id: int
    attempt_id: int | None = None
    exam_title: str
    class_id: int | None = None
    class_name: str | None = None
    school_name: str | None = None
    major_name: str | None = None
    student_no: str
    student_name: str
    attempt_status: str
    submitted_at: datetime | None = None
    total_score: int | None = None
    max_score: int
    scoring_status: str
    objective_score: int | None = None
    subjective_score: int | None = None
    pending_manual_count: int = 0
    remark: str | None = None


class StudentGradePage(BaseModel):
    items: list[StudentGradeItem]
    total: int
    page: int
    page_size: int


class GradeFilterMeta(BaseModel):
    schools: list[str]
    majors: list[str]
    classes: list[dict]
    exams: list[dict]


class ReconcileOut(BaseModel):
    exam_id: int
    participants: int
    upserted_attempts: int
    timed_out: int
    marked_absent: int
    skipped: bool


class GradePaperQuestion(BaseModel):
    exam_question_id: int
    position: int
    type: str
    title: str
    content: str
    score: int
    reference_answer: Any = None
    explanation: str | None = None
    student_answer: Any = None
    earned_score: int | None = None
    is_correct: bool | None = None
    grader_comment: str | None = None
    needs_manual_grading: bool = False


class StudentGradeDetail(BaseModel):
    grade: StudentGradeItem
    exam_id: int
    exam_title: str
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    duration_minutes: int
    scores_published: bool
    questions: list[GradePaperQuestion]


class ExamScoreItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_id: int
    attempt_id: int | None = None
    # Business identity is id_card; student_no is optional/legacy (may mirror id_card in projection).
    student_no: str
    id_card: str | None = None
    student_name: str
    class_id: int | None = None
    class_name: str | None = None
    school_name: str | None = None
    major_name: str | None = None
    attempt_status: str
    submitted_at: datetime | None = None
    total_score: int | None = None
    max_score: int
    scoring_status: str
    pending_manual_count: int = 0
    remark: str | None = None


class ExamScorePage(BaseModel):
    items: list[ExamScoreItem]
    total: int
    page: int
    page_size: int


def _require_student_user(db: Session, user_id: int, admin: User) -> User:
    user = db.get(User, user_id)
    if user is None or user.role != "student" or user.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="Student not found")
    return user


def _grade_filters(
    *,
    org_id: int,
    user_id: int | None = None,
    exam_id: int | None = None,
    class_id: int | None = None,
    school_name: str | None = None,
    major_name: str | None = None,
    scoring_status: str | None = None,
    keyword: str | None = None,
    min_score: int | None = None,
    max_score: int | None = None,
) -> list:
    filters = [StudentExamGrade.org_id == org_id]
    if user_id is not None:
        filters.append(StudentExamGrade.user_id == user_id)
    if exam_id is not None:
        filters.append(StudentExamGrade.exam_id == exam_id)
    if class_id is not None:
        filters.append(StudentExamGrade.class_id == class_id)
    if school_name:
        filters.append(StudentExamGrade.school_name == school_name.strip())
    if major_name:
        filters.append(StudentExamGrade.major_name == major_name.strip())
    if scoring_status:
        filters.append(StudentExamGrade.scoring_status == scoring_status)
    if keyword:
        like = f"%{keyword.strip()}%"
        filters.append(
            (StudentExamGrade.student_no.ilike(like))
            | (StudentExamGrade.student_name.ilike(like))
            | (StudentExamGrade.exam_title.ilike(like))
        )
    if min_score is not None:
        filters.append(StudentExamGrade.total_score >= min_score)
    if max_score is not None:
        filters.append(StudentExamGrade.total_score <= max_score)
    return filters


@router.get("/admin/grades/meta", response_model=GradeFilterMeta)
def grade_filter_meta(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Distinct schools / majors / classes / exams for grade archive filters."""
    from .org_models import ClassRoom

    schools = [
        name
        for name in db.scalars(
            select(StudentExamGrade.school_name)
            .where(
                StudentExamGrade.org_id == admin.org_id,
                StudentExamGrade.school_name.is_not(None),
            )
            .distinct()
            .order_by(StudentExamGrade.school_name)
        ).all()
        if name
    ]
    majors = [
        name
        for name in db.scalars(
            select(StudentExamGrade.major_name)
            .where(
                StudentExamGrade.org_id == admin.org_id,
                StudentExamGrade.major_name.is_not(None),
            )
            .distinct()
            .order_by(StudentExamGrade.major_name)
        ).all()
        if name
    ]
    classes = [
        {
            "id": row.id,
            "name": row.name,
            "school_name": row.school_name,
            "major_name": row.major_name,
        }
        for row in db.scalars(
            select(ClassRoom)
            .where(ClassRoom.org_id == admin.org_id)
            .order_by(ClassRoom.name)
        ).all()
    ]
    exams = [
        {"id": row.id, "title": row.title}
        for row in db.scalars(
            select(Exam)
            .where(
                Exam.org_id == admin.org_id,
                Exam.deleted_at.is_(None),
            )
            .order_by(Exam.id.desc())
        ).all()
    ]
    return GradeFilterMeta(
        schools=schools, majors=majors, classes=classes, exams=exams
    )


@router.post("/admin/grades/export")
def export_grades_by_exam(
    exam_id: int = Query(..., gt=0),
    class_id: int | None = Query(default=None, gt=0),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Export one exam's grades (optional class). Includes id card + paper detail sheets."""
    from .grade_export import create_exam_grade_export_job
    from .org_models import ClassRoom

    exam = db.get(Exam, exam_id)
    if exam is None or exam.org_id != admin.org_id or exam.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Exam not found")
    if class_id is not None:
        room = db.get(ClassRoom, class_id)
        if room is None or room.org_id != admin.org_id:
            raise HTTPException(status_code=422, detail="班级不存在")
    try:
        job = create_exam_grade_export_job(
            db, exam=exam, admin_id=admin.id, class_id=class_id
        )
        db.commit()
        db.refresh(job)
    except ValueError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    return {
        "id": job.id,
        "exam_id": job.exam_id,
        "format": job.format,
        "status": job.status,
        "file_name": job.file_name,
        "row_count": job.row_count,
        "created_at": job.created_at,
        "download_url": f"/api/admin/export-jobs/{job.id}/download",
    }


@router.post("/admin/exams/{exam_id}/reconcile-grades", response_model=ReconcileOut)
def reconcile_exam_grade_roster(
    exam_id: int,
    force: bool = Query(default=False),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Reconcile roster → grades: score finishers, mark ABSENT (not 0) for no-shows."""
    from .grade_reconcile import reconcile_exam_grades

    exam = db.get(Exam, exam_id)
    if exam is None or exam.org_id != admin.org_id or exam.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Exam not found")
    result = reconcile_exam_grades(
        db, exam, force=force, only_if_closed=not force
    )
    db.commit()
    return ReconcileOut(
        exam_id=result.exam_id,
        participants=result.participants,
        upserted_attempts=result.upserted_attempts,
        timed_out=result.timed_out,
        marked_absent=result.marked_absent,
        skipped=result.skipped,
    )


@router.get("/admin/grades", response_model=StudentGradePage)
def list_org_grades(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    user_id: int | None = Query(default=None, gt=0),
    exam_id: int | None = Query(default=None, gt=0),
    class_id: int | None = Query(default=None, gt=0),
    school_name: str | None = Query(default=None, max_length=120),
    major_name: str | None = Query(default=None, max_length=120),
    scoring_status: str | None = Query(default=None, max_length=20),
    keyword: str | None = Query(default=None, max_length=100),
    min_score: int | None = Query(default=None, ge=0),
    max_score: int | None = Query(default=None, ge=0),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Org-wide grade archive with school / major / class / student filters."""
    # Lazy reconcile when browsing a closed exam (skipped if already done).
    if exam_id is not None:
        from .grade_reconcile import maybe_reconcile_exam

        exam = db.get(Exam, exam_id)
        if exam is not None and exam.org_id == admin.org_id:
            maybe_reconcile_exam(db, exam_id)
            db.commit()

    filters = _grade_filters(
        org_id=admin.org_id,
        user_id=user_id,
        exam_id=exam_id,
        class_id=class_id,
        school_name=school_name,
        major_name=major_name,
        scoring_status=scoring_status,
        keyword=keyword,
        min_score=min_score,
        max_score=max_score,
    )
    total = db.scalar(
        select(func.count()).select_from(StudentExamGrade).where(*filters)
    ) or 0
    rows = db.scalars(
        select(StudentExamGrade)
        .where(*filters)
        .order_by(
            StudentExamGrade.submitted_at.desc(),
            StudentExamGrade.id.desc(),
        )
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return StudentGradePage(
        items=[StudentGradeItem.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/admin/students/{user_id}/grades",
    response_model=StudentGradePage,
)
def list_student_grades(
    user_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    exam_id: int | None = Query(default=None, gt=0),
    class_id: int | None = Query(default=None, gt=0),
    scoring_status: str | None = Query(default=None, max_length=20),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Paginated grade archive for one student (projection table)."""
    _require_student_user(db, user_id, admin)

    filters = [
        StudentExamGrade.org_id == admin.org_id,
        StudentExamGrade.user_id == user_id,
    ]
    if exam_id is not None:
        filters.append(StudentExamGrade.exam_id == exam_id)
    if class_id is not None:
        filters.append(StudentExamGrade.class_id == class_id)
    if scoring_status:
        filters.append(StudentExamGrade.scoring_status == scoring_status)

    total = db.scalar(
        select(func.count()).select_from(StudentExamGrade).where(*filters)
    ) or 0
    rows = db.scalars(
        select(StudentExamGrade)
        .where(*filters)
        .order_by(StudentExamGrade.submitted_at.desc(), StudentExamGrade.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return StudentGradePage(
        items=[StudentGradeItem.model_validate(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get(
    "/admin/students/{user_id}/grades/{attempt_id}",
    response_model=StudentGradeDetail,
)
def get_student_grade_paper(
    user_id: int,
    attempt_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Grade summary plus publish-time paper (snapshots) and answers."""
    _require_student_user(db, user_id, admin)

    grade = db.scalar(
        select(StudentExamGrade).where(
            StudentExamGrade.org_id == admin.org_id,
            StudentExamGrade.user_id == user_id,
            StudentExamGrade.attempt_id == attempt_id,
        )
    )
    if grade is None:
        # Fallback: attempt exists but projection not yet synced.
        attempt = db.get(ExamAttempt, attempt_id)
        if (
            attempt is None
            or attempt.user_id != user_id
            or attempt.status not in ("SUBMITTED", "TIMED_OUT")
        ):
            raise HTTPException(status_code=404, detail="Grade not found")
        exam = db.get(Exam, attempt.exam_id)
        if exam is None or exam.org_id != admin.org_id:
            raise HTTPException(status_code=404, detail="Grade not found")
        from .grade_projection import upsert_student_exam_grade

        grade = upsert_student_exam_grade(db, attempt)
        db.commit()
        if grade is None:
            raise HTTPException(status_code=404, detail="Grade not found")
        db.refresh(grade)

    exam = db.get(Exam, grade.exam_id)
    if exam is None or exam.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="Exam not found")

    rows, snapshots = load_exam_content(db, exam.id)
    answers = {
        item.exam_question_id: item
        for item in db.scalars(
            select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt_id)
        ).all()
    }

    questions: list[GradePaperQuestion] = []
    for link, question in rows:
        snapshot = snapshots.get(link.id)
        qtype = snapshot.type if snapshot else question.type
        title = snapshot.title if snapshot else question.title
        content = snapshot.content if snapshot else question.content
        reference = snapshot.answer if snapshot else question.answer
        explanation = (
            snapshot.explanation if snapshot else getattr(question, "explanation", None)
        )
        item = answers.get(link.id)
        needs_manual = False
        if qtype == "SHORT_ANSWER":
            needs_manual = item is None or item.graded_at is None
        elif qtype == "PROGRAMMING":
            needs_manual = item is None or item.earned_score is None

        questions.append(
            GradePaperQuestion(
                exam_question_id=link.id,
                position=link.position,
                type=qtype,
                title=title,
                content=content or "",
                score=link.score,
                reference_answer=reference,
                explanation=explanation,
                student_answer=item.answer if item else None,
                earned_score=item.earned_score if item else None,
                is_correct=item.is_correct if item else None,
                grader_comment=item.grader_comment if item else None,
                needs_manual_grading=needs_manual,
            )
        )

    return StudentGradeDetail(
        grade=StudentGradeItem.model_validate(grade),
        exam_id=exam.id,
        exam_title=exam.title,
        starts_at=exam.starts_at,
        ends_at=exam.ends_at,
        duration_minutes=exam.duration_minutes,
        scores_published=bool(exam.scores_published),
        questions=questions,
    )


def _score_item_from_grade(row: StudentExamGrade, *, id_card: str | None = None) -> ExamScoreItem:
    """ABSENT always surfaces NULL score (never 0) and 「未考试」 remark."""
    from .grade_reconcile import ABSENT_REMARK

    is_absent = row.scoring_status == "ABSENT" or row.attempt_status == "ABSENT"
    return ExamScoreItem(
        id=row.id,
        user_id=row.user_id,
        attempt_id=None if is_absent else row.attempt_id,
        student_no=row.student_no,
        id_card=id_card,
        student_name=row.student_name,
        class_id=row.class_id,
        class_name=row.class_name,
        school_name=row.school_name,
        major_name=row.major_name,
        attempt_status="ABSENT" if is_absent else row.attempt_status,
        submitted_at=None if is_absent else row.submitted_at,
        total_score=None if is_absent else row.total_score,
        max_score=row.max_score,
        scoring_status="ABSENT" if is_absent else row.scoring_status,
        pending_manual_count=0 if is_absent else row.pending_manual_count,
        remark=ABSENT_REMARK if is_absent else row.remark,
    )


def _participant_identity(student: Any, user_id: int) -> tuple[str, str, str | None]:
    """Prefer id_card as business identity; student_no is optional legacy."""
    fallback = str(user_id)
    id_card = (getattr(student, "id_card", None) if student is not None else None) or None
    code = (
        (getattr(student, "student_no", None) if student is not None else None)
        or id_card
        or (getattr(student, "phone", None) if student is not None else None)
        or fallback
    )
    name = (getattr(student, "real_name", None) if student is not None else None) or fallback
    return code[:64], name[:120], id_card


@router.get(
    "/admin/exams/{exam_id}/scores",
    response_model=ExamScorePage,
)
def list_exam_scores(
    exam_id: int,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
    class_id: int | None = Query(default=None, gt=0),
    student_no: str | None = Query(default=None, max_length=64),
    min_score: int | None = Query(default=None, ge=0),
    max_score: int | None = Query(default=None, ge=0),
    scoring_status: str | None = Query(default=None, max_length=20),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Roster scores for one exam.

    Assigned participants who never started appear as ABSENT / 「未考试」
    with a null score (not 0). Closed exams are reconciled into the projection;
    open exams still include missing assignees as display-only ABSENT rows.
    """
    exam = db.get(Exam, exam_id)
    if exam is None or exam.org_id != admin.org_id or exam.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Exam not found")

    from .exam_models import ExamParticipant
    from .grade_reconcile import (
        ABSENT_REMARK,
        _exam_max_score,
        _identity_maps,
        exam_window_closed,
        reconcile_exam_grades,
    )

    if exam_window_closed(exam):
        reconcile_exam_grades(db, exam, force=False, only_if_closed=True)
        db.commit()

    grade_rows = db.scalars(
        select(StudentExamGrade).where(
            StudentExamGrade.org_id == admin.org_id,
            StudentExamGrade.exam_id == exam_id,
        )
    ).all()
    grades_by_user = {row.user_id: row for row in grade_rows}

    participants = db.scalars(
        select(ExamParticipant).where(ExamParticipant.exam_id == exam_id)
    ).all()

    all_user_ids = {p.user_id for p in participants} | set(grades_by_user.keys())
    students, rooms = _identity_maps(db, list(all_user_ids)) if all_user_ids else ({}, {})

    items_all: list[ExamScoreItem] = []
    if participants:
        max_points = _exam_max_score(db, exam_id)
        for part in participants:
            existing = grades_by_user.pop(part.user_id, None)
            student = students.get(part.user_id)
            if existing is not None:
                items_all.append(
                    _score_item_from_grade(
                        existing,
                        id_card=getattr(student, "id_card", None) if student else None,
                    )
                )
                continue
            room = rooms.get(part.class_id) if part.class_id else None
            if room is None and student is not None and student.class_id:
                room = rooms.get(student.class_id)
            resolved_class_id = part.class_id or (student.class_id if student else None)
            code, name, id_card_value = _participant_identity(student, part.user_id)
            items_all.append(
                ExamScoreItem(
                    id=-part.user_id,
                    user_id=part.user_id,
                    attempt_id=None,
                    student_no=code,
                    id_card=id_card_value,
                    student_name=name,
                    class_id=resolved_class_id,
                    class_name=room.name if room else None,
                    school_name=student.school_name if student else None,
                    major_name=student.major_name if student else None,
                    attempt_status="ABSENT",
                    submitted_at=None,
                    total_score=None,
                    max_score=max_points,
                    scoring_status="ABSENT",
                    pending_manual_count=0,
                    remark=ABSENT_REMARK,
                )
            )
        # Walk-in attempts not on the assignee list still appear.
        for leftover in grades_by_user.values():
            student = students.get(leftover.user_id)
            items_all.append(
                _score_item_from_grade(
                    leftover,
                    id_card=getattr(student, "id_card", None) if student else None,
                )
            )
    else:
        items_all = [
            _score_item_from_grade(
                row,
                id_card=(
                    getattr(students.get(row.user_id), "id_card", None)
                    if students.get(row.user_id)
                    else None
                ),
            )
            for row in grade_rows
        ]

    # Query param kept as student_no for compatibility; match 身份证 / 学号 / 姓名.
    needle = (student_no or "").strip().lower()

    def _match(item: ExamScoreItem) -> bool:
        if class_id is not None and item.class_id != class_id:
            return False
        if needle:
            haystack = " ".join(
                [
                    item.id_card or "",
                    item.student_no or "",
                    item.student_name or "",
                ]
            ).lower()
            if needle not in haystack:
                return False
        if scoring_status and item.scoring_status != scoring_status:
            return False
        if min_score is not None:
            if item.total_score is None or item.total_score < min_score:
                return False
        if max_score is not None:
            if item.total_score is None or item.total_score > max_score:
                return False
        return True

    filtered = [item for item in items_all if _match(item)]
    filtered.sort(
        key=lambda item: (
            1 if item.scoring_status == "ABSENT" else 0,
            -(item.total_score if item.total_score is not None else -1),
            item.id_card or item.student_no or "",
        )
    )
    total = len(filtered)
    start = (page - 1) * page_size
    page_items = filtered[start : start + page_size]
    return ExamScorePage(
        items=page_items,
        total=total,
        page=page,
        page_size=page_size,
    )

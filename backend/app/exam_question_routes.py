"""Exam question assembly API."""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import get_db
from .exam_models import Exam, ExamQuestion, ExamQuestionSnapshot
from .exam_question_schemas import (
    ExamQuestionAdd,
    ExamQuestionItem,
    ExamQuestionList,
    ExamQuestionPatch,
)
from .question_models import ProgrammingProblem, Question, TestCase
from .models import User
from .security import current_user, require_admin

router = APIRouter(tags=["exam-questions"])


def get_exam_or_404(db: Session, exam_id: int) -> Exam:
    exam = db.get(Exam, exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="Exam not found")
    return exam


def ensure_draft(exam: Exam) -> None:
    if exam.status != "DRAFT":
        raise HTTPException(status_code=409, detail="Only draft exams can be modified")


def ensure_can_view_exam(exam: Exam, user: User) -> None:
    if user.role != "admin" and exam.status != "PUBLISHED":
        raise HTTPException(status_code=404, detail="Exam not found")
    if (
        user.role != "admin"
        and getattr(exam, "archive_status", "ACTIVE") == "ARCHIVED"
        and not getattr(exam, "student_paper_visible", True)
    ):
        raise HTTPException(status_code=403, detail="该考试已归档，试卷不可查看")


def get_question_or_404(db: Session, question_id: int) -> Question:
    question = db.get(Question, question_id)
    if question is None or question.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Question not found")
    return question


def parse_options_from_content(content: str) -> list[dict]:
    """Parse legacy `content` with options embedded as `A. xxx` lines.

    Mirrors frontend `parseQuestionContent`: lines before the first option
    line form the stem, options must be consecutive single-letter lines.
    Returns [] when no real option list is found so choice rendering falls
    back to content parsing instead of showing an empty list.
    """
    import re

    if not content:
        return []
    pattern = re.compile(r"^\s*([A-Z])\s*[.．、)）]\s*(.*)$")
    lines = content.splitlines()
    options: list[dict] = []
    in_options = False
    for line in lines:
        m = pattern.match(line)
        if m:
            options.append({"key": m.group(1), "text": (m.group(2) or "").strip()})
            in_options = True
            continue
        if in_options:
            break
    if len(options) < 2:
        return []
    return options


def build_item(link: ExamQuestion, question: Question | None) -> dict:
    snapshot = getattr(link, "_snapshot", None)
    content_source = snapshot or question
    if content_source is None:
        raise HTTPException(status_code=409, detail="Published exam snapshot is missing")
    programming = getattr(link, "_programming_public", None)
    if snapshot and snapshot.programming:
        programming = {
            "allowed_languages": snapshot.programming["allowed_languages"],
            "time_limit_ms": snapshot.programming["time_limit_ms"],
            "memory_limit_kb": snapshot.programming["memory_limit_kb"],
            "test_cases": [
                {"id": index, **case}
                for index, case in enumerate(snapshot.programming["test_cases"], 1)
                if case["is_public"]
            ],
        }
    return {
        "id": link.id,
        "question_id": question.id if question else link.question_id,
        "question_code": content_source.question_code,
        "type": content_source.type,
        "title": content_source.title,
        "content": content_source.content,
        "options": parse_options_from_content(content_source.content or ""),
        "difficulty": content_source.difficulty,
        "position": link.position,
        "score": link.score,
        "programming": programming,
    }


def attach_programming_public(db: Session, links_questions: list) -> None:
    """Attach public-only programming config to each link for build_item.

    Only `is_public` test cases are exposed; hidden cases must never leak
    to students through this endpoint.
    """
    for link, question in links_questions:
        if question.type != "PROGRAMMING":
            link._programming_public = None
            continue
        problem = db.scalar(
            select(ProgrammingProblem).where(
                ProgrammingProblem.question_id == question.id
            )
        )
        if problem is None:
            link._programming_public = None
            continue
        public_cases = db.scalars(
            select(TestCase)
            .where(
                TestCase.programming_problem_id == problem.id,
                TestCase.is_public.is_(True),
            )
            .order_by(TestCase.id)
        ).all()
        link._programming_public = {
            "id": problem.id,
            "allowed_languages": problem.allowed_languages,
            "time_limit_ms": problem.time_limit_ms,
            "memory_limit_kb": problem.memory_limit_kb,
            "test_cases": [
                {
                    "id": c.id,
                    "input_data": c.input_data,
                    "expected_output": c.expected_output,
                    "is_public": True,
                    "score": c.score,
                }
                for c in public_cases
            ],
        }


@router.get("/exams/{exam_id}/questions", response_model=ExamQuestionList)
def list_exam_questions(
    exam_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    exam = get_exam_or_404(db, exam_id)
    ensure_can_view_exam(exam, user)
    rows = db.execute(
        select(ExamQuestion, Question)
        .outerjoin(Question, Question.id == ExamQuestion.question_id)
        .where(ExamQuestion.exam_id == exam_id)
        .order_by(ExamQuestion.position.asc())
    ).all()
    links = [link for link, _ in rows]
    snapshots = db.scalars(
        select(ExamQuestionSnapshot).where(ExamQuestionSnapshot.exam_question_id.in_([link.id for link in links]))
    ).all() if links else []
    snapshot_by_link = {snapshot.exam_question_id: snapshot for snapshot in snapshots}
    for link in links:
        link._snapshot = snapshot_by_link.get(link.id)
    if exam.status == "DRAFT":
        attach_programming_public(db, rows)
    items = [build_item(link, question) for link, question in rows]
    return {
        "exam_id": exam_id,
        "items": items,
        "total_questions": len(items),
        "total_score": sum(item["score"] for item in items),
    }


@router.post("/exams/{exam_id}/questions", response_model=ExamQuestionItem, status_code=201)
def add_exam_question(
    exam_id: int,
    payload: ExamQuestionAdd,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    exam = get_exam_or_404(db, exam_id)
    ensure_draft(exam)
    question = get_question_or_404(db, payload.question_id)
    link = ExamQuestion(
        exam_id=exam_id,
        question_id=payload.question_id,
        position=payload.position,
        score=payload.score,
    )
    db.add(link)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Question already added to this exam, or position is already used",
        )
    db.refresh(link)
    attach_programming_public(db, [(link, question)])
    return build_item(link, question)


@router.patch(
    "/exams/{exam_id}/questions/{question_id}",
    response_model=ExamQuestionItem,
)
def patch_exam_question(
    exam_id: int,
    question_id: int,
    payload: ExamQuestionPatch,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    exam = get_exam_or_404(db, exam_id)
    ensure_draft(exam)
    link = db.scalar(
        select(ExamQuestion).where(
            ExamQuestion.exam_id == exam_id,
            ExamQuestion.question_id == question_id,
        )
    )
    if link is None:
        raise HTTPException(status_code=404, detail="Question is not in this exam")

    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(link, field, value)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=409,
            detail="Position is already used by another question in this exam",
        )
    db.refresh(link)
    question = get_question_or_404(db, question_id)
    attach_programming_public(db, [(link, question)])
    return build_item(link, question)


@router.delete("/exams/{exam_id}/questions/{question_id}", status_code=204)
def remove_exam_question(
    exam_id: int,
    question_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    exam = get_exam_or_404(db, exam_id)
    ensure_draft(exam)
    link = db.scalar(
        select(ExamQuestion).where(
            ExamQuestion.exam_id == exam_id,
            ExamQuestion.question_id == question_id,
        )
    )
    if link is None:
        raise HTTPException(status_code=404, detail="Question is not in this exam")
    db.delete(link)
    db.commit()

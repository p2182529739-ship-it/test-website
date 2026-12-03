"""Exam publishing API with participant snapshot and access channels."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import get_db
from .exam_access import create_access_channel, ensure_exam_schedule, expand_assignees_to_user_ids
from .exam_models import (
    Exam,
    ExamAccessChannel,
    ExamAssignee,
    ExamParticipant,
    ExamQuestion,
    ExamQuestionSnapshot,
)
from .models import User
from .org_models import ClassRoom
from .question_models import ProgrammingProblem, Question, TestCase
from .security import require_admin

router = APIRouter(tags=["exam-publishing"])


@router.post("/exams/{exam_id}/publish")
def publish_exam(
    exam_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    exam = db.get(Exam, exam_id)
    if exam is None or exam.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="Exam not found")
    if exam.status != "DRAFT":
        raise HTTPException(status_code=409, detail="Only draft exams can be published")

    ensure_exam_schedule(exam, require_window=True)

    question_count = db.scalar(select(func.count(ExamQuestion.id)).where(ExamQuestion.exam_id == exam_id)) or 0
    if question_count == 0:
        raise HTTPException(status_code=400, detail="Cannot publish an exam without questions")

    rows = db.execute(
        select(ExamQuestion, Question)
        .join(Question, Question.id == ExamQuestion.question_id)
        .where(ExamQuestion.exam_id == exam_id)
        .order_by(ExamQuestion.position)
    ).all()
    for link, question in rows:
        problem = db.scalar(select(ProgrammingProblem).where(ProgrammingProblem.question_id == question.id))
        programming = None
        if problem:
            cases = db.scalars(
                select(TestCase).where(TestCase.programming_problem_id == problem.id).order_by(TestCase.id)
            ).all()
            programming = {
                "allowed_languages": problem.allowed_languages,
                "time_limit_ms": problem.time_limit_ms,
                "memory_limit_kb": problem.memory_limit_kb,
                "test_cases": [
                    {
                        "input_data": case.input_data,
                        "expected_output": case.expected_output,
                        "is_public": case.is_public,
                        "score": case.score,
                    }
                    for case in cases
                ],
            }
        db.add(
            ExamQuestionSnapshot(
                exam_question_id=link.id,
                question_code=question.question_code,
                type=question.type,
                title=question.title,
                content=question.content,
                difficulty=question.difficulty,
                answer=question.answer,
                explanation=question.explanation,
                programming=programming,
                qa_rubrics=getattr(question, "qa_rubrics", None),
            )
        )

    now = datetime.now(timezone.utc)
    pairs = expand_assignees_to_user_ids(db, exam_id)
    for user_id, class_id in pairs:
        db.add(ExamParticipant(exam_id=exam.id, user_id=user_id, class_id=class_id, created_at=now))

    channels_out = []
    general, general_token = create_access_channel(
        db, exam_id=exam.id, name="默认入口", class_id=None, code_prefix="EX"
    )
    channels_out.append(
        {
            "id": general.id,
            "exam_id": exam.id,
            "class_id": None,
            "name": general.name,
            "exam_code": general.exam_code,
            "token_hint": general.token_hint,
            "is_active": True,
            "entry_token": general_token,
            "entry_path": f"/exam/entry/{general_token}",
        }
    )

    class_assignees = db.scalars(
        select(ExamAssignee).where(ExamAssignee.exam_id == exam_id, ExamAssignee.class_id.is_not(None))
    ).all()
    for item in class_assignees:
        room = db.get(ClassRoom, item.class_id)
        channel, raw_token = create_access_channel(
            db,
            exam_id=exam.id,
            name=room.name if room else f"班级入口 {item.class_id}",
            class_id=item.class_id,
            code_prefix="CL",
        )
        channels_out.append(
            {
                "id": channel.id,
                "exam_id": exam.id,
                "class_id": item.class_id,
                "name": channel.name,
                "exam_code": channel.exam_code,
                "token_hint": channel.token_hint,
                "is_active": True,
                "entry_token": raw_token,
                "entry_path": f"/exam/entry/{raw_token}",
            }
        )

    exam.status = "PUBLISHED"
    try:
        db.commit()
        db.refresh(exam)
    except Exception:
        db.rollback()
        raise

    return {
        "exam_id": exam.id,
        "title": exam.title,
        "status": exam.status,
        "question_count": question_count,
        "participant_count": len(pairs),
        "starts_at": exam.starts_at,
        "ends_at": exam.ends_at,
        "access_channels": channels_out,
    }


@router.get("/exams/{exam_id}/access-channels")
def list_access_channels(
    exam_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    exam = db.get(Exam, exam_id)
    if exam is None or exam.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="Exam not found")
    rows = db.scalars(
        select(ExamAccessChannel).where(ExamAccessChannel.exam_id == exam_id).order_by(ExamAccessChannel.id)
    ).all()
    return [
        {
            "id": row.id,
            "exam_id": row.exam_id,
            "class_id": row.class_id,
            "name": row.name,
            "exam_code": row.exam_code,
            "token_hint": row.token_hint,
            "is_active": row.is_active,
            "entry_path": None,
            "entry_token": None,
        }
        for row in rows
    ]


@router.post("/exams/{exam_id}/access-channels/{channel_id}/regenerate")
def regenerate_access_channel(
    exam_id: int,
    channel_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    exam = db.get(Exam, exam_id)
    if exam is None or exam.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="Exam not found")
    channel = db.get(ExamAccessChannel, channel_id)
    if channel is None or channel.exam_id != exam_id:
        raise HTTPException(status_code=404, detail="入口不存在")
    channel.is_active = False
    new_channel, raw_token = create_access_channel(
        db,
        exam_id=exam_id,
        name=channel.name,
        class_id=channel.class_id,
        code_prefix="EX" if channel.class_id is None else "CL",
    )
    db.commit()
    db.refresh(new_channel)
    return {
        "id": new_channel.id,
        "exam_id": new_channel.exam_id,
        "class_id": new_channel.class_id,
        "name": new_channel.name,
        "exam_code": new_channel.exam_code,
        "token_hint": new_channel.token_hint,
        "is_active": True,
        "entry_token": raw_token,
        "entry_path": f"/exam/entry/{raw_token}",
    }

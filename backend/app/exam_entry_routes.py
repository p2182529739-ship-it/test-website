"""Student exam entry by code or secure token."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import get_db
from .exam_access import assert_can_enter_exam, hash_entry_token
from .exam_models import Exam, ExamAccessChannel
from .models import User
from .security import current_user

router = APIRouter(tags=["exam-entry"])


class ExamCodeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    exam_code: str = Field(min_length=4, max_length=32)


def _entry_payload(exam: Exam, channel: ExamAccessChannel) -> dict:
    return {
        "exam_id": exam.id,
        "title": exam.title,
        "description": exam.description,
        "duration_minutes": exam.duration_minutes,
        "starts_at": exam.starts_at,
        "ends_at": exam.ends_at,
        "channel_id": channel.id,
        "channel_name": channel.name,
        "exam_code": channel.exam_code,
        "class_id": channel.class_id,
    }


@router.post("/exam-entries/by-code")
def enter_by_code(
    payload: ExamCodeIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    code = payload.exam_code.strip().upper()
    channel = db.scalar(
        select(ExamAccessChannel).where(
            ExamAccessChannel.exam_code == code,
            ExamAccessChannel.is_active.is_(True),
        )
    )
    if channel is None:
        raise HTTPException(status_code=404, detail="考试码无效或已停用")
    exam = db.get(Exam, channel.exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="考试不存在")
    assert_can_enter_exam(db, exam, user)
    return _entry_payload(exam, channel)


@router.get("/exam-entries/{token}")
def enter_by_token(
    token: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    token_hash = hash_entry_token(token)
    channel = db.scalar(
        select(ExamAccessChannel).where(
            ExamAccessChannel.token_hash == token_hash,
            ExamAccessChannel.is_active.is_(True),
        )
    )
    if channel is None:
        raise HTTPException(status_code=404, detail="考试链接无效或已停用")
    exam = db.get(Exam, channel.exam_id)
    if exam is None:
        raise HTTPException(status_code=404, detail="考试不存在")
    assert_can_enter_exam(db, exam, user)
    return _entry_payload(exam, channel)

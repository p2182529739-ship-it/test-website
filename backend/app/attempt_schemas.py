"""Schemas for student exam attempts and answers."""

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class AttemptOut(BaseModel):
    id: int
    exam_id: int
    status: str
    started_at: datetime
    submitted_at: datetime | None
    total_score: int | None
    max_score: int
    server_now: datetime
    focus_leave_count: int = 0
    last_focus_left_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class AttemptSummary(BaseModel):
    """Compact attempt row for history lists (student + admin)."""

    id: int
    exam_id: int
    user_id: int
    username: str | None = None
    status: str
    started_at: datetime
    submitted_at: datetime | None
    total_score: int | None
    max_score: int | None = None
    scores_published: bool = True
    scores_pending: bool = False
    focus_leave_count: int = 0

    model_config = ConfigDict(from_attributes=True)


class MyAttemptPage(BaseModel):
    items: list[AttemptSummary]
    total: int
    page: int
    page_size: int


class ExamAttemptAdminPage(BaseModel):
    exam_id: int
    items: list[AttemptSummary]
    total: int
    page: int
    page_size: int


class AnswerIn(BaseModel):
    exam_question_id: int = Field(gt=0)
    answer: Any


class AnswerOut(BaseModel):
    exam_question_id: int
    answer: Any
    earned_score: int | None
    is_correct: bool | None
    judge_detail: dict | list | None = None


class ProgrammingJudgeOut(BaseModel):
    exam_question_id: int
    kind: str
    is_correct: bool | None
    earned_score: int | None = None
    judge_detail: dict | list | None = None


class AttemptDetail(BaseModel):
    attempt: AttemptOut
    answers: list[AnswerOut]


class ResultAnswer(BaseModel):
    exam_question_id: int
    position: int
    title: str
    type: str
    answer: Any
    earned_score: int | None
    is_correct: bool | None
    grader_comment: str | None = None
    judge_detail: dict | list | None = None
    needs_manual_grading: bool = False


class ResultOut(BaseModel):
    attempt_id: int
    exam_id: int
    status: str
    total_score: int | None
    max_score: int | None = None
    submitted_at: datetime | None
    answers: list[ResultAnswer]
    paper_visible: bool = True
    archive_status: str = "ACTIVE"
    scores_published: bool = True
    scores_pending: bool = False

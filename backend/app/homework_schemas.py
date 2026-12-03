"""Homework request/response schemas."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

HomeworkStatus = Literal["DRAFT", "PUBLISHED", "CLOSED"]


class HomeworkCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    starts_at: datetime | None = None
    due_at: datetime | None = None
    allow_late: bool = False
    max_submissions: int = Field(default=0, ge=0, le=100)


class HomeworkPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    starts_at: datetime | None = None
    due_at: datetime | None = None
    allow_late: bool | None = None
    max_submissions: int | None = Field(default=None, ge=0, le=100)

    @model_validator(mode="after")
    def require_field(self):
        if not self.model_fields_set:
            raise ValueError("PATCH body must contain at least one field")
        return self


class HomeworkQuestionIn(BaseModel):
    question_id: int = Field(gt=0)
    position: int = Field(ge=1)
    score: int = Field(default=10, ge=0, le=1000)


class HomeworkQuestionsReplace(BaseModel):
    items: list[HomeworkQuestionIn] = Field(default_factory=list, max_length=200)


class HomeworkAssigneesIn(BaseModel):
    class_ids: list[int] = Field(default_factory=list, max_length=200)


class HomeworkQuestionOut(BaseModel):
    id: int
    question_id: int
    position: int
    score: int
    question_code: str | None = None
    type: str | None = None
    title: str | None = None
    content: str | None = None
    difficulty: str | None = None
    programming: dict | None = None
    options: list[dict] | None = None


class HomeworkOut(BaseModel):
    id: int
    org_id: int
    title: str
    description: str | None
    starts_at: datetime | None
    due_at: datetime | None
    allow_late: bool
    max_submissions: int
    status: HomeworkStatus
    created_by: int
    created_at: datetime
    updated_at: datetime
    question_count: int = 0
    class_ids: list[int] = Field(default_factory=list)
    class_names: list[str] = Field(default_factory=list)


class HomeworkDetail(HomeworkOut):
    questions: list[HomeworkQuestionOut] = Field(default_factory=list)


class HomeworkPage(BaseModel):
    items: list[HomeworkOut]
    total: int
    page: int
    page_size: int


class HomeworkAnswerIn(BaseModel):
    answer: Any


class HomeworkJudgeOut(BaseModel):
    homework_question_id: int
    kind: Literal["RUN", "SUBMIT"]
    is_correct: bool | None
    earned_score: int | None = None
    attempt_no: int | None = None
    submissions_used: int | None = None
    max_submissions: int | None = None
    judge_detail: dict | list | None = None


class HomeworkScoreRow(BaseModel):
    user_id: int
    username: str | None = None
    homework_question_id: int
    question_title: str | None = None
    attempt_no: int
    is_correct: bool | None
    earned_score: int | None
    created_at: datetime


class StudentHomeworkSummary(BaseModel):
    id: int
    title: str
    description: str | None
    starts_at: datetime | None
    due_at: datetime | None
    allow_late: bool
    max_submissions: int
    status: HomeworkStatus
    question_count: int
    submitted_count: int = 0
    earned_total: int | None = None
    max_total: int | None = None

"""Schemas for adding and managing questions in exams."""
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ExamQuestionAdd(BaseModel):
    question_id: int = Field(gt=0)
    position: int = Field(gt=0)
    score: int = Field(gt=0)


class ExamQuestionPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    position: int | None = Field(default=None, gt=0)
    score: int | None = Field(default=None, gt=0)

    @model_validator(mode="after")
    def validate_patch(self):
        if not self.model_fields_set:
            raise ValueError("PATCH body must contain at least one field")
        if "position" in self.model_fields_set and self.position is None:
            raise ValueError("position cannot be null")
        if "score" in self.model_fields_set and self.score is None:
            raise ValueError("score cannot be null")
        return self


class ExamQuestionItem(BaseModel):
    id: int
    question_id: int
    question_code: str
    type: str
    title: str
    content: str
    options: list[dict] = Field(default_factory=list)
    difficulty: str
    position: int
    score: int
    programming: dict | None = None

    model_config = ConfigDict(from_attributes=True)


class ExamQuestionList(BaseModel):
    exam_id: int
    items: list[ExamQuestionItem]
    total_questions: int
    total_score: int

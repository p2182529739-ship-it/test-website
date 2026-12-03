"""Exam management request/response schemas."""
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from .exam_access import as_aware

ExamStatus = Literal["DRAFT", "PUBLISHED"]
ArchiveStatus = Literal["ACTIVE", "ARCHIVED"]
RuntimeStatus = Literal["DRAFT", "SCHEDULED", "ONGOING", "ENDED", "ARCHIVED"]
ExamCreationMode = Literal["ORIGINAL", "CLONE", "SITTING"]
AssigneeKind = Literal["OPEN", "CLASS", "MEMBERS", "MIXED"]


class ExamCreate(BaseModel):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    duration_minutes: int = Field(default=60, ge=1, le=1440)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    scores_published: bool = False
    # None = count only; >0 force-submit when focus-leave count reaches limit.
    focus_leave_limit: int | None = Field(default=None, ge=1, le=100)
    category_ids: list[int] = Field(default_factory=list, max_length=50)

    @model_validator(mode="after")
    def validate_text(self):
        if not self.title.strip():
            raise ValueError("title cannot be blank")
        if self.description is not None and len(self.description) > 10000:
            raise ValueError("description must be at most 10000 characters")
        starts = as_aware(self.starts_at)
        ends = as_aware(self.ends_at)
        if starts is not None and ends is not None and starts >= ends:
            raise ValueError("starts_at must be earlier than ends_at")
        return self


class ExamPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=10000)
    duration_minutes: int | None = Field(default=None, ge=1, le=1440)
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    scores_published: bool | None = None
    focus_leave_limit: int | None = Field(default=None, ge=1, le=100)
    category_ids: list[int] | None = Field(default=None, max_length=50)

    @model_validator(mode="after")
    def validate_patch(self):
        if not self.model_fields_set:
            raise ValueError("PATCH body must contain at least one field")
        if "title" in self.model_fields_set and (self.title is None or not self.title.strip()):
            raise ValueError("title cannot be blank")
        if "duration_minutes" in self.model_fields_set and self.duration_minutes is None:
            raise ValueError("duration_minutes cannot be null")
        starts = as_aware(self.starts_at) if "starts_at" in self.model_fields_set else None
        ends = as_aware(self.ends_at) if "ends_at" in self.model_fields_set else None
        if starts is not None and ends is not None and starts >= ends:
            raise ValueError("starts_at must be earlier than ends_at")
        return self


class ExamCategoryBrief(BaseModel):
    id: int
    name: str
    full_path: str | None = None


class ExamOut(BaseModel):
    id: int
    title: str
    description: str | None
    duration_minutes: int
    status: ExamStatus
    org_id: int
    starts_at: datetime | None = None
    ends_at: datetime | None = None
    archived_at: datetime | None = None
    archive_status: Literal["ACTIVE", "ARCHIVED"] = "ACTIVE"
    student_paper_visible: bool = True
    scores_published: bool = False
    focus_leave_limit: int | None = None
    runtime_status: RuntimeStatus = "DRAFT"
    source_exam_id: int | None = None
    root_exam_id: int | None = None
    lineage_count: int = 1
    sitting_count: int = 1
    creation_mode: ExamCreationMode = "ORIGINAL"
    sitting_label: str | None = None
    assignee_kind: AssigneeKind = "OPEN"
    category_ids: list[int] = Field(default_factory=list)
    categories: list[ExamCategoryBrief] = Field(default_factory=list)
    class_names: list[str] = Field(default_factory=list)
    created_by: int
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ExamPage(BaseModel):
    items: list[ExamOut]
    total: int
    page: int
    page_size: int


class ExamSittingCreate(BaseModel):
    """Same-paper sitting: new window/roster, questions unchanged."""

    model_config = ConfigDict(extra="forbid")

    starts_at: datetime | None = None
    ends_at: datetime | None = None
    class_ids: list[int] = Field(default_factory=list, max_length=100)
    user_ids: list[int] = Field(default_factory=list, max_length=500)

    @model_validator(mode="after")
    def validate_sitting(self):
        starts = as_aware(self.starts_at)
        ends = as_aware(self.ends_at)
        if starts is not None and ends is not None and starts >= ends:
            raise ValueError("starts_at must be earlier than ends_at")
        if len(set(self.class_ids)) != len(self.class_ids):
            raise ValueError("class_ids must be unique")
        if len(set(self.user_ids)) != len(self.user_ids):
            raise ValueError("user_ids must be unique")
        return self


class ExamAssigneeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_ids: list[int] = Field(default_factory=list, max_length=500)
    class_ids: list[int] = Field(default_factory=list, max_length=100)


class ExamAssigneeOut(BaseModel):
    id: int
    exam_id: int
    user_id: int | None
    class_id: int | None
    username: str | None = None
    class_name: str | None = None


class ExamParticipantOut(BaseModel):
    user_id: int
    username: str
    class_id: int | None = None
    class_name: str | None = None


class ExamAccessChannelOut(BaseModel):
    id: int
    exam_id: int
    class_id: int | None
    name: str
    exam_code: str
    token_hint: str
    is_active: bool
    entry_path: str | None = None
    entry_token: str | None = None

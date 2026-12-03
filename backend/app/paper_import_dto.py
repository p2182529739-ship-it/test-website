"""Unified import DTO shared by Word (and future Excel/JSON) parsers.

Parsers emit these structures; commit services validate and persist.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

ParseStatus = Literal["recognized", "needs_review", "failed"]
DuplicateStrategy = Literal["import_all", "skip_duplicates", "manual"]
ImportMode = Literal["bank", "exam"]


class ParsedProgrammingCase(BaseModel):
    model_config = ConfigDict(extra="forbid")
    input_data: str = ""
    expected_output: str = ""
    is_public: bool = True
    score: int = 1


class ParsedProgramming(BaseModel):
    model_config = ConfigDict(extra="forbid")
    allowed_languages: list[str] = Field(default_factory=lambda: ["c", "cpp"])
    time_limit_ms: int = 2000
    memory_limit_kb: int = 131072
    test_cases: list[ParsedProgrammingCase] = Field(default_factory=list)


class ParsedQuestion(BaseModel):
    """One question extracted from a source document."""

    model_config = ConfigDict(extra="ignore")
    client_key: str = Field(min_length=1, max_length=64)
    source_number: str | None = None
    group_name: str | None = None
    question_code: str = Field(min_length=1, max_length=40)
    type: str
    title: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1)
    difficulty: str = "MEDIUM"
    answer: Any = None
    explanation: str | None = None
    score: int = Field(default=5, ge=1, le=100000)
    tag_ids: list[int] = Field(default_factory=list, max_length=50)
    tag_hints: list[str] = Field(default_factory=list)
    programming: ParsedProgramming | None = None
    content_hash: str | None = None
    parse_status: ParseStatus = "needs_review"
    warnings: list[str] = Field(default_factory=list)
    raw_text: str | None = None
    selected: bool = True
    is_duplicate: bool = False
    duplicate_of_id: int | None = None
    duplicate_of_code: str | None = None
    force_import: bool = False


class ParsedPaperMeta(BaseModel):
    model_config = ConfigDict(extra="ignore")
    title: str | None = None
    description: str | None = None
    course: str | None = None
    duration_minutes: int | None = Field(default=None, ge=1, le=24 * 60)
    total_score: int | None = Field(default=None, ge=1, le=1000000)


class ParsedDocument(BaseModel):
    """Unified output of any format parser."""

    model_config = ConfigDict(extra="ignore")
    source_name: str
    source_format: str
    paper: ParsedPaperMeta = Field(default_factory=ParsedPaperMeta)
    questions: list[ParsedQuestion] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    unrecognized_blocks: list[str] = Field(default_factory=list)
    duplicate_count: int = 0
    importable_count: int = 0


class BankCommitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_name: str | None = None
    duplicate_strategy: DuplicateStrategy = "manual"
    questions: list[ParsedQuestion] = Field(min_length=1, max_length=2000)


class ExamCommitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_name: str | None = None
    duplicate_strategy: DuplicateStrategy = "manual"
    # Existing model requires exam_questions.question_id → always create/reuse bank rows.
    sync_to_bank: bool = True
    paper: ParsedPaperMeta
    questions: list[ParsedQuestion] = Field(min_length=1, max_length=2000)


class ImportFailureItem(BaseModel):
    source_number: str | None = None
    question_code: str | None = None
    title: str | None = None
    reason: str


class BankCommitResult(BaseModel):
    total: int
    created: int
    skipped: int
    failed: int
    queued_for_review: int = 0
    failures: list[ImportFailureItem] = Field(default_factory=list)


class ExamCommitResult(BaseModel):
    exam_id: int
    exam_title: str
    total: int
    created_questions: int
    reused_questions: int
    linked: int
    skipped: int
    failed: int
    failures: list[ImportFailureItem] = Field(default_factory=list)

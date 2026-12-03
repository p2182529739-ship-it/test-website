"""Pydantic schemas for student practice (P3 / P3.1 / P3.2)."""

from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


FeedbackMode = Literal["IMMEDIATE", "END"]
PracticeStatus = Literal["IN_PROGRESS", "FINISHED"]
QuestionType = Literal[
    "SINGLE_CHOICE",
    "MULTIPLE_CHOICE",
    "TRUE_FALSE",
    "FILL_BLANK",
    "PROGRAMMING",
    "SHORT_ANSWER",
]
Difficulty = Literal["EASY", "MEDIUM", "HARD"]
PracticeSolveStatus = Literal["UNSEEN", "ATTEMPTED", "SOLVED", "MASTERED"]
SubmissionKind = Literal["RUN", "SUBMIT"]
SetVisibility = Literal["PRIVATE", "ORG"]


class PracticeModuleOut(BaseModel):
    id: int
    name: str
    full_path: str | None
    parent_id: int | None
    depth: int
    sort_order: int
    question_count: int
    children: list["PracticeModuleOut"] = Field(default_factory=list)


class PracticePreviewOut(BaseModel):
    available_count: int
    tag_id: int | None = None
    tag_path: str | None = None
    stage_id: int | None = None
    category_id: int | None = None
    question_type: QuestionType | None = None
    difficulty: Difficulty | None = None
    from_wrong_book: bool = False
    objective_only: bool = False


class PracticeSessionCreate(BaseModel):
    tag_id: int | None = None
    stage_id: int | None = None
    category_id: int | None = None
    question_type: QuestionType | None = None
    difficulty: Difficulty | None = None
    count: int = Field(default=10, ge=1, le=100)
    feedback_mode: FeedbackMode = "IMMEDIATE"
    from_wrong_book: bool = False
    objective_only: bool = False
    time_limit_seconds: int | None = Field(default=None, ge=60, le=86400)


PaperPracticeMode = Literal["BRUSH", "MOCK"]


class PracticeExamPaperOut(BaseModel):
    exam_id: int
    title: str
    duration_minutes: int
    question_count: int
    practiceable_count: int
    finished_at: datetime | None = None
    attempt_status: Literal["SUBMITTED", "TIMED_OUT"]


class PracticeExamPaperQuestionOut(BaseModel):
    position: int
    question_id: int | None = None
    question_code: str | None = None
    type: QuestionType | None = None
    title: str | None = None
    difficulty: Difficulty | None = None
    practiceable: bool
    skip_reason: str | None = None


class PracticeExamPaperDetailOut(BaseModel):
    exam_id: int
    title: str
    duration_minutes: int
    finished_at: datetime | None = None
    attempt_status: Literal["SUBMITTED", "TIMED_OUT"]
    questions: list[PracticeExamPaperQuestionOut]
    practiceable_count: int
    skipped_count: int


class PracticeExamPaperStartIn(BaseModel):
    mode: PaperPracticeMode = "BRUSH"
    time_limit_seconds: int | None = Field(default=None, ge=60, le=86400)
    use_exam_duration: bool = False


class PracticeAnswerSubmit(BaseModel):
    position: int = Field(ge=1)
    answer: Any = None


class PracticeDraftIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    drafts: dict[str, Any] = Field(default_factory=dict)


class PracticeQuestionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    position: int
    question_id: int
    question_code: str
    type: QuestionType
    title: str
    content: str
    options: list[dict] = Field(default_factory=list)
    difficulty: Difficulty
    is_submitted: bool
    answer: Any = None
    is_correct: bool | None = None
    correct_answer: Any = None
    explanation: str | None = None
    programming: dict | None = None
    judge_detail: dict | list | None = None


class PracticeSessionSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    status: PracticeStatus
    feedback_mode: FeedbackMode
    tag_id: int | None
    tag_path: str | None
    stage_id: int | None = None
    category_id: int | None = None
    from_wrong_book: bool = False
    time_limit_seconds: int | None = None
    source_exam_id: int | None = None
    question_type: QuestionType | None
    difficulty: Difficulty | None
    requested_count: int
    actual_count: int
    correct_count: int
    wrong_count: int
    unanswered_count: int
    accuracy: float | None = None
    started_at: datetime
    finished_at: datetime | None
    duration_seconds: int | None


class PracticeSessionDetail(PracticeSessionSummary):
    questions: list[PracticeQuestionOut]
    draft_answers: dict[str, Any] | None = None


class PracticeExamPaperStartOut(PracticeSessionDetail):
    skipped_unavailable_count: int = 0


class PracticeAnswerResult(BaseModel):
    position: int
    is_submitted: bool
    is_correct: bool | None = None
    answer: Any = None
    correct_answer: Any = None
    explanation: str | None = None
    judge_detail: dict | list | None = None
    revealed: bool


class PracticeHistoryPage(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[PracticeSessionSummary]


class WrongQuestionOut(BaseModel):
    question_id: int
    question_code: str
    type: QuestionType
    title: str
    difficulty: Difficulty
    wrong_count: int
    last_wrong_at: datetime
    last_session_id: int | None = None
    last_my_answer: Any = None
    correct_answer: Any = None
    explanation: str | None = None
    content: str
    options: list[dict] = Field(default_factory=list)


class WrongQuestionPage(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[WrongQuestionOut]


class PracticeBankQuestionOut(BaseModel):
    id: int
    question_code: str
    type: QuestionType
    title: str
    difficulty: Difficulty
    status: PracticeSolveStatus = "UNSEEN"


class PracticeBankPage(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[PracticeBankQuestionOut]


class PracticeSoloQuestionOut(BaseModel):
    id: int
    question_code: str
    type: QuestionType
    title: str
    content: str
    options: list[dict] = Field(default_factory=list)
    difficulty: Difficulty
    status: PracticeSolveStatus = "UNSEEN"
    programming: dict | None = None


class PracticeSoloSubmitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer: Any = None


class PracticeSoloSubmitOut(BaseModel):
    question_id: int
    kind: SubmissionKind
    is_correct: bool | None = None
    answer: Any = None
    correct_answer: Any = None
    explanation: str | None = None
    judge_detail: dict | list | None = None
    status: PracticeSolveStatus
    revealed: bool = False


class PracticeSubmissionOut(BaseModel):
    id: int
    question_id: int
    kind: SubmissionKind
    language: str | None = None
    is_correct: bool | None = None
    judge_detail: dict | list | None = None
    created_at: datetime


class PracticeFavoriteOut(BaseModel):
    question_id: int
    question_code: str
    type: QuestionType
    title: str
    difficulty: Difficulty
    status: PracticeSolveStatus = "UNSEEN"
    created_at: datetime


class PracticeNoteOut(BaseModel):
    question_id: int
    body: str
    updated_at: datetime


class PracticeNoteIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: str = Field(min_length=0, max_length=8000)


class PracticeSetCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    visibility: SetVisibility = "PRIVATE"
    question_ids: list[int] = Field(default_factory=list)


class PracticeSetUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=2000)
    visibility: SetVisibility | None = None


class PracticeSetItemsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    question_ids: list[int] = Field(default_factory=list)


class PracticeSetItemOut(BaseModel):
    question_id: int
    position: int
    question_code: str
    type: QuestionType
    title: str
    difficulty: Difficulty
    status: PracticeSolveStatus = "UNSEEN"


class PracticeSetSummary(BaseModel):
    id: int
    title: str
    description: str | None = None
    visibility: SetVisibility
    created_by_role: str
    owner_user_id: int
    item_count: int
    solved_count: int = 0
    created_at: datetime
    updated_at: datetime
    is_owner: bool = False


class PracticeSetDetail(PracticeSetSummary):
    items: list[PracticeSetItemOut] = Field(default_factory=list)


class PracticeSetStartOut(BaseModel):
    set_id: int
    next_question_id: int | None = None
    solved_count: int
    item_count: int
    done: bool = False


class PracticeHeatDay(BaseModel):
    date: date
    count: int


class PracticeTagAccuracy(BaseModel):
    tag_id: int
    tag_name: str
    attempt_count: int
    correct_count: int
    accuracy: float | None = None


class PracticeProgressSummary(BaseModel):
    solved_count: int
    attempted_count: int
    favorite_count: int
    wrong_active_count: int
    streak_days: int
    heat: list[PracticeHeatDay] = Field(default_factory=list)
    tag_accuracy: list[PracticeTagAccuracy] = Field(default_factory=list)


class PracticeDailyOut(BaseModel):
    challenge_date: date
    question_id: int | None = None
    question_code: str | None = None
    title: str | None = None
    type: QuestionType | None = None
    difficulty: Difficulty | None = None
    status: PracticeSolveStatus = "UNSEEN"
    completed: bool = False


class PracticeDailyPut(BaseModel):
    model_config = ConfigDict(extra="forbid")
    challenge_date: date | None = None
    question_id: int


PracticeModuleOut.model_rebuild()

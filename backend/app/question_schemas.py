"""Question-bank request/response schemas (Phase 2 Step 2)."""
from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

QuestionType = Literal[
    'SINGLE_CHOICE',
    'MULTIPLE_CHOICE',
    'TRUE_FALSE',
    'FILL_BLANK',
    'PROGRAMMING',
    'SHORT_ANSWER',
]
Difficulty = Literal['EASY', 'MEDIUM', 'HARD']


class QaRubricIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    points: int = Field(ge=0, le=100000)
    description: str | None = Field(default=None, max_length=2000)

class TestCaseIn(BaseModel):
    input_data: str = Field(max_length=100000)
    expected_output: str = Field(max_length=100000)
    is_public: bool = False
    score: int = Field(ge=0, le=100000)

class TestCaseOut(TestCaseIn):
    id: int
    model_config = ConfigDict(from_attributes=True)

class ProgrammingIn(BaseModel):
    allowed_languages: list[str] = Field(min_length=1, max_length=20)
    time_limit_ms: int = Field(default=2000, ge=1, le=120000)
    memory_limit_kb: int = Field(default=131072, ge=1024, le=1048576)
    test_cases: list[TestCaseIn] = Field(default_factory=list, max_length=200)

    @model_validator(mode='after')
    def check_languages(self):
        if len(set(self.allowed_languages)) != len(self.allowed_languages) or any(not x.strip() for x in self.allowed_languages):
            raise ValueError('allowed_languages must be nonempty and unique')
        return self

class ProgrammingOut(BaseModel):
    id: int
    allowed_languages: list[str]
    time_limit_ms: int
    memory_limit_kb: int
    test_cases: list[TestCaseOut]

class TagIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    category: str | None = Field(default=None, max_length=100)
    parent_id: int | None = Field(default=None, ge=1)
    sort_order: int = Field(default=0, ge=0)
    is_active: bool = True

class TagOut(TagIn):
    id: int
    full_path: str | None = None
    depth: int = 0
    model_config = ConfigDict(from_attributes=True)


class LearningStageIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    parent_id: int | None = Field(default=None, ge=1)
    sort_order: int = Field(default=0, ge=0)
    is_active: bool = True


class LearningStageOut(LearningStageIn):
    id: int
    full_path: str | None = None
    depth: int = 0
    model_config = ConfigDict(from_attributes=True)


class ExamCategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    parent_id: int | None = Field(default=None, ge=1)
    sort_order: int = Field(default=0, ge=0)
    is_active: bool = True


class ExamCategoryOut(ExamCategoryIn):
    id: int
    full_path: str | None = None
    depth: int = 0
    model_config = ConfigDict(from_attributes=True)


class QuestionIn(BaseModel):
    question_code: str = Field(min_length=1, max_length=40)
    type: QuestionType
    title: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1)
    difficulty: Difficulty
    answer: Any = None
    explanation: str | None = None
    tag_ids: list[int] = Field(default_factory=list, max_length=50)
    stage_ids: list[int] = Field(default_factory=list, max_length=50)
    category_ids: list[int] = Field(default_factory=list, max_length=50)
    programming: ProgrammingIn | None = None
    qa_rubrics: list[QaRubricIn] | None = None

    @model_validator(mode='after')
    def check_question(self):
        if len(set(self.tag_ids)) != len(self.tag_ids) or any(i < 1 for i in self.tag_ids):
            raise ValueError('tag_ids must contain unique positive integers')
        if len(set(self.stage_ids)) != len(self.stage_ids) or any(i < 1 for i in self.stage_ids):
            raise ValueError('stage_ids must contain unique positive integers')
        if len(set(self.category_ids)) != len(self.category_ids) or any(
            i < 1 for i in self.category_ids
        ):
            raise ValueError('category_ids must contain unique positive integers')
        a = self.answer
        if self.type == 'SINGLE_CHOICE' and (not isinstance(a, str) or not a.strip()):
            raise ValueError('SINGLE_CHOICE answer must be a nonempty option string, e.g. A')
        if self.type == 'MULTIPLE_CHOICE' and (not isinstance(a, list) or not a or any(not isinstance(x, str) or not x.strip() for x in a) or len(set(a)) != len(a)):
            raise ValueError('MULTIPLE_CHOICE answer must be a nonempty list of unique option strings')
        if self.type == 'TRUE_FALSE' and not isinstance(a, bool):
            raise ValueError('TRUE_FALSE answer must be true or false')
        if self.type == 'FILL_BLANK' and (not isinstance(a, (str, list)) or (isinstance(a, str) and not a.strip()) or (isinstance(a, list) and (not a or any(not isinstance(x, str) or not x.strip() for x in a)))):
            raise ValueError('FILL_BLANK answer must be a string or nonempty list of strings')
        if self.type == 'PROGRAMMING':
            if self.programming is None:
                raise ValueError('PROGRAMMING requires programming configuration')
            if a is not None:
                raise ValueError('PROGRAMMING answer must be null; judge uses test cases')
            if self.qa_rubrics:
                raise ValueError('qa_rubrics only applies to SHORT_ANSWER questions')
        elif self.programming is not None:
            raise ValueError('programming configuration only applies to PROGRAMMING questions')
        if self.type == 'SHORT_ANSWER':
            if not isinstance(a, str) or not a.strip():
                raise ValueError('SHORT_ANSWER requires a nonempty reference answer string')
            if self.qa_rubrics is not None and len(self.qa_rubrics) == 0:
                raise ValueError('qa_rubrics must be omitted or nonempty')
        elif self.qa_rubrics is not None:
            raise ValueError('qa_rubrics only applies to SHORT_ANSWER questions')
        return self

class QuestionPatch(BaseModel):
    """Partial update. Omitted fields are preserved; explicit tag_ids=[] clears tags."""
    model_config = ConfigDict(extra='forbid')
    question_code: str | None = Field(default=None, min_length=1, max_length=40)
    type: QuestionType | None = None
    title: str | None = Field(default=None, min_length=1, max_length=255)
    content: str | None = Field(default=None, min_length=1)
    difficulty: Difficulty | None = None
    answer: Any = None
    explanation: str | None = None
    tag_ids: list[int] | None = Field(default=None, max_length=50)
    stage_ids: list[int] | None = Field(default=None, max_length=50)
    category_ids: list[int] | None = Field(default=None, max_length=50)
    programming: ProgrammingIn | None = None
    qa_rubrics: list[QaRubricIn] | None = None

    @model_validator(mode='after')
    def validate_patch(self):
        provided = self.model_fields_set
        if not provided:
            raise ValueError('PATCH body must contain at least one field')
        required = {'question_code', 'type', 'title', 'content', 'difficulty'}
        if any(getattr(self, name) is None for name in required & provided):
            raise ValueError('Required question fields cannot be null')
        if 'tag_ids' in provided:
            ids = self.tag_ids
            if ids is None or len(set(ids)) != len(ids) or any(i < 1 for i in ids):
                raise ValueError('tag_ids must be a list of unique positive integers')
        if 'stage_ids' in provided:
            ids = self.stage_ids
            if ids is None or len(set(ids)) != len(ids) or any(i < 1 for i in ids):
                raise ValueError('stage_ids must be a list of unique positive integers')
        if 'category_ids' in provided:
            ids = self.category_ids
            if ids is None or len(set(ids)) != len(ids) or any(i < 1 for i in ids):
                raise ValueError('category_ids must be a list of unique positive integers')
        return self

class QuestionPublic(BaseModel):
    id: int
    question_code: str
    type: QuestionType
    title: str
    content: str
    difficulty: Difficulty
    created_at: datetime
    tags: list[TagOut]
    stages: list[LearningStageOut] = Field(default_factory=list)
    categories: list[ExamCategoryOut] = Field(default_factory=list)
    programming: dict[str, Any] | None = None  # public limits/languages, never hidden cases
    # Rubrics titles/points may be shown to graders only via admin endpoints.

class QuestionAdmin(QuestionPublic):
    answer: Any = None
    explanation: str | None = None
    created_by: int
    qa_rubrics: list[dict[str, Any]] | None = None

class Page(BaseModel):
    items: list[QuestionPublic | QuestionAdmin]
    total: int
    page: int
    page_size: int

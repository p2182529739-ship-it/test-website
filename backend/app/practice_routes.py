"""Student practice / wrong-book / solo bank APIs (P3 + P3.1)."""

from __future__ import annotations

import random
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from .attempt_routes import grade_answer
from .db import get_db
from .exam_question_routes import parse_options_from_content
from .models import User
from .practice_models import (
    PracticeAnswer,
    PracticeQuestionStat,
    PracticeSession,
    PracticeSubmission,
    PracticeWrongItem,
)
from .attempt_models import ExamAttempt
from .exam_models import Exam, ExamQuestion
from .practice_schemas import (
    PracticeAnswerResult,
    PracticeAnswerSubmit,
    PracticeBankPage,
    PracticeBankQuestionOut,
    PracticeDraftIn,
    PracticeExamPaperDetailOut,
    PracticeExamPaperOut,
    PracticeExamPaperQuestionOut,
    PracticeExamPaperStartIn,
    PracticeExamPaperStartOut,
    PracticeHistoryPage,
    PracticeModuleOut,
    PracticePreviewOut,
    PracticeQuestionOut,
    PracticeSessionCreate,
    PracticeSessionDetail,
    PracticeSessionSummary,
    PracticeSoloQuestionOut,
    PracticeSoloSubmitIn,
    PracticeSoloSubmitOut,
    PracticeSubmissionOut,
    WrongQuestionOut,
    WrongQuestionPage,
)
from .practice_service import master_wrong_item, record_practice_result, record_submission
from .question_models import ProgrammingProblem, Question, QuestionTag, Tag, TestCase
from .security import current_user

router = APIRouter(prefix="/student/practice", tags=["student-practice"])

OBJECTIVE_TYPES = (
    "SINGLE_CHOICE",
    "MULTIPLE_CHOICE",
    "TRUE_FALSE",
    "FILL_BLANK",
)
PRACTICE_POOL_TYPES = (*OBJECTIVE_TYPES, "PROGRAMMING")


def require_student(user: User) -> User:
    if user.role != "student":
        raise HTTPException(
            status_code=403, detail="Only students can use practice features"
        )
    return user


def _as_aware(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def collect_descendant_tag_ids(db: Session, root_id: int) -> list[int]:
    result = [root_id]
    frontier = [root_id]
    while frontier:
        children = db.scalars(
            select(Tag.id).where(Tag.parent_id.in_(frontier), Tag.is_active.is_(True))
        ).all()
        frontier = list(children)
        result.extend(frontier)
    return result


def build_module_tree(db: Session) -> list[PracticeModuleOut]:
    tags = db.scalars(
        select(Tag).where(Tag.is_active.is_(True)).order_by(Tag.sort_order, Tag.id)
    ).all()
    counts = dict(
        db.execute(
            select(QuestionTag.tag_id, func.count())
            .select_from(QuestionTag)
            .join(Question, Question.id == QuestionTag.question_id)
            .where(Question.type.in_(PRACTICE_POOL_TYPES), Question.deleted_at.is_(None))
            .group_by(QuestionTag.tag_id)
        ).all()
    )

    nodes: dict[int, PracticeModuleOut] = {}
    for tag in tags:
        nodes[tag.id] = PracticeModuleOut(
            id=tag.id,
            name=tag.name,
            full_path=tag.full_path,
            parent_id=tag.parent_id,
            depth=tag.depth,
            sort_order=tag.sort_order,
            question_count=int(counts.get(tag.id, 0)),
            children=[],
        )

    for tag in sorted(tags, key=lambda item: item.depth, reverse=True):
        node = nodes[tag.id]
        if tag.parent_id and tag.parent_id in nodes:
            nodes[tag.parent_id].question_count += node.question_count

    roots: list[PracticeModuleOut] = []
    for tag in tags:
        node = nodes[tag.id]
        if tag.parent_id and tag.parent_id in nodes:
            nodes[tag.parent_id].children.append(node)
        else:
            roots.append(node)
    return roots


def filtered_question_query(
    db: Session,
    *,
    user: User,
    tag_id: int | None,
    question_type: str | None,
    difficulty: str | None,
    from_wrong_book: bool,
    stage_id: int | None = None,
    category_id: int | None = None,
    objective_only: bool = False,
) -> Select:
    from .category_routes import collect_descendant_category_ids
    from .question_models import QuestionCategory, QuestionStage
    from .stage_routes import collect_descendant_stage_ids

    query = select(Question).where(Question.deleted_at.is_(None))
    if question_type:
        query = query.where(Question.type == question_type)
    elif objective_only:
        query = query.where(Question.type.in_(OBJECTIVE_TYPES))
    else:
        query = query.where(Question.type.in_(PRACTICE_POOL_TYPES))
    if difficulty:
        query = query.where(Question.difficulty == difficulty)
    if stage_id is not None:
        stage_ids = collect_descendant_stage_ids(db, stage_id)
        query = query.where(
            Question.id.in_(
                select(QuestionStage.question_id).where(QuestionStage.stage_id.in_(stage_ids))
            )
        )
    if category_id is not None:
        category_ids = collect_descendant_category_ids(db, category_id)
        query = query.where(
            Question.id.in_(
                select(QuestionCategory.question_id).where(
                    QuestionCategory.category_id.in_(category_ids)
                )
            )
        )

    if tag_id is not None:
        tag = db.get(Tag, tag_id)
        if tag is None or not tag.is_active:
            raise HTTPException(status_code=404, detail="Knowledge module not found")
        tag_ids = collect_descendant_tag_ids(db, tag_id)
        query = query.where(
            Question.id.in_(
                select(QuestionTag.question_id).where(QuestionTag.tag_id.in_(tag_ids))
            )
        )

    if from_wrong_book:
        wrong_ids = (
            select(PracticeWrongItem.question_id)
            .where(
                PracticeWrongItem.user_id == user.id,
                PracticeWrongItem.mastered_at.is_(None),
            )
            .distinct()
        )
        query = query.where(Question.id.in_(wrong_ids))
    return query


def public_programming(db: Session, question_id: int) -> dict | None:
    problem = db.scalar(
        select(ProgrammingProblem).where(ProgrammingProblem.question_id == question_id)
    )
    if problem is None:
        return None
    cases = db.scalars(
        select(TestCase)
        .where(
            TestCase.programming_problem_id == problem.id,
            TestCase.is_public.is_(True),
        )
        .order_by(TestCase.id)
    ).all()
    return {
        "id": problem.id,
        "allowed_languages": problem.allowed_languages,
        "time_limit_ms": problem.time_limit_ms,
        "memory_limit_kb": problem.memory_limit_kb,
        "test_cases": [
            {
                "id": case.id,
                "input_data": case.input_data,
                "expected_output": case.expected_output,
                "is_public": case.is_public,
                "score": case.score,
            }
            for case in cases
        ],
    }


def can_reveal(session: PracticeSession, item: PracticeAnswer) -> bool:
    if session.status == "FINISHED":
        return True
    if session.feedback_mode == "IMMEDIATE" and item.is_submitted:
        return True
    return False


def serialize_question(
    db: Session, session: PracticeSession, item: PracticeAnswer
) -> PracticeQuestionOut:
    from .programming_judge import public_judge_detail

    revealed = can_reveal(session, item)
    programming = None
    if item.question_type == "PROGRAMMING":
        programming = public_programming(db, item.question_id)
    return PracticeQuestionOut(
        position=item.position,
        question_id=item.question_id,
        question_code=item.question_code,
        type=item.question_type,  # type: ignore[arg-type]
        title=item.title,
        content=item.content,
        options=parse_options_from_content(item.content or ""),
        difficulty=item.difficulty,  # type: ignore[arg-type]
        is_submitted=item.is_submitted,
        answer=item.answer if item.is_submitted else None,
        is_correct=item.is_correct if revealed else None,
        correct_answer=item.expected_answer if revealed else None,
        explanation=item.explanation if revealed else None,
        programming=programming,
        judge_detail=(
            public_judge_detail(item.judge_detail)
            if revealed and item.question_type == "PROGRAMMING"
            else None
        ),
    )


def summarize_session(session: PracticeSession) -> PracticeSessionSummary:
    graded = session.correct_count + session.wrong_count
    accuracy = (
        round(session.correct_count / graded, 4) if graded > 0 else None
    )
    return PracticeSessionSummary(
        id=session.id,
        status=session.status,  # type: ignore[arg-type]
        feedback_mode=session.feedback_mode,  # type: ignore[arg-type]
        tag_id=session.tag_id,
        tag_path=session.tag_path,
        stage_id=session.stage_id,
        category_id=session.category_id,
        from_wrong_book=bool(session.from_wrong_book),
        time_limit_seconds=session.time_limit_seconds,
        source_exam_id=session.source_exam_id,
        question_type=session.question_type,  # type: ignore[arg-type]
        difficulty=session.difficulty,  # type: ignore[arg-type]
        requested_count=session.requested_count,
        actual_count=session.actual_count,
        correct_count=session.correct_count,
        wrong_count=session.wrong_count,
        unanswered_count=session.unanswered_count,
        accuracy=accuracy,
        started_at=session.started_at,
        finished_at=session.finished_at,
        duration_seconds=session.duration_seconds,
    )


def recompute_stats(db: Session, session: PracticeSession) -> None:
    items = db.scalars(
        select(PracticeAnswer).where(PracticeAnswer.session_id == session.id)
    ).all()
    correct = sum(1 for item in items if item.is_correct is True)
    wrong = sum(1 for item in items if item.is_correct is False)
    unanswered = sum(1 for item in items if not item.is_submitted)
    session.correct_count = correct
    session.wrong_count = wrong
    session.unanswered_count = unanswered


def get_owned_session(db: Session, session_id: int, user: User) -> PracticeSession:
    session = db.get(PracticeSession, session_id)
    if session is None or session.user_id != user.id:
        raise HTTPException(status_code=404, detail="Practice session not found")
    return session


def finish_in_progress_session(db: Session, session: PracticeSession) -> None:
    if session.status != "IN_PROGRESS":
        return
    now = datetime.now(timezone.utc)
    session.status = "FINISHED"
    session.finished_at = now
    session.duration_seconds = max(
        0, int((now - _as_aware(session.started_at)).total_seconds())
    )
    recompute_stats(db, session)


def _solve_status(db: Session, user_id: int, question_id: int) -> str:
    stat = db.scalar(
        select(PracticeQuestionStat).where(
            PracticeQuestionStat.user_id == user_id,
            PracticeQuestionStat.question_id == question_id,
        )
    )
    return stat.status if stat else "UNSEEN"


def _grade_solo(
    db: Session, question: Question, answer: Any
) -> tuple[bool | None, dict | list | None]:
    if question.type == "SHORT_ANSWER":
        return None, None
    if question.type == "PROGRAMMING":
        from .programming_judge import judge_practice_programming

        auto_correct, detail = judge_practice_programming(
            db, question_id=question.id, submitted=answer
        )
        return auto_correct, detail
    _, correct = grade_answer(question.type, question.answer, answer)
    return bool(correct), None


@router.get("/modules", response_model=list[PracticeModuleOut])
def list_practice_modules(
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    return build_module_tree(db)


@router.get("/preview", response_model=PracticePreviewOut)
def preview_practice_pool(
    tag_id: int | None = Query(default=None, ge=1),
    stage_id: int | None = Query(default=None, ge=1),
    category_id: int | None = Query(default=None, ge=1),
    question_type: str | None = Query(default=None),
    difficulty: str | None = Query(default=None),
    from_wrong_book: bool = Query(default=False),
    objective_only: bool = Query(default=False),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    question_type = question_type or None
    difficulty = difficulty or None
    if question_type and question_type not in (
        *OBJECTIVE_TYPES,
        "PROGRAMMING",
        "SHORT_ANSWER",
    ):
        raise HTTPException(status_code=422, detail="Invalid question_type")
    if difficulty and difficulty not in ("EASY", "MEDIUM", "HARD"):
        raise HTTPException(status_code=422, detail="Invalid difficulty")

    query = filtered_question_query(
        db,
        user=user,
        tag_id=tag_id,
        question_type=question_type,
        difficulty=difficulty,
        from_wrong_book=from_wrong_book,
        stage_id=stage_id,
        category_id=category_id,
        objective_only=objective_only,
    )
    available = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    tag_path = None
    if tag_id is not None:
        tag = db.get(Tag, tag_id)
        tag_path = tag.full_path if tag else None
    return PracticePreviewOut(
        available_count=available,
        tag_id=tag_id,
        tag_path=tag_path,
        stage_id=stage_id,
        category_id=category_id,
        question_type=question_type,  # type: ignore[arg-type]
        difficulty=difficulty,  # type: ignore[arg-type]
        from_wrong_book=from_wrong_book,
        objective_only=objective_only,
    )


@router.get("/questions", response_model=PracticeBankPage)
def list_practice_bank(
    tag_id: int | None = Query(default=None, ge=1),
    stage_id: int | None = Query(default=None, ge=1),
    category_id: int | None = Query(default=None, ge=1),
    question_type: str | None = Query(default=None),
    difficulty: str | None = Query(default=None),
    status: str | None = Query(default=None),
    objective_only: bool = Query(default=False),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    question_type = question_type or None
    difficulty = difficulty or None
    status = (status or "").upper() or None
    if status and status not in ("UNSEEN", "ATTEMPTED", "SOLVED", "MASTERED"):
        raise HTTPException(status_code=422, detail="Invalid status")

    query = filtered_question_query(
        db,
        user=user,
        tag_id=tag_id,
        question_type=question_type,
        difficulty=difficulty,
        from_wrong_book=False,
        stage_id=stage_id,
        category_id=category_id,
        objective_only=objective_only,
    )
    rows = list(db.scalars(query.order_by(Question.id.desc())).all())
    items: list[PracticeBankQuestionOut] = []
    for q in rows:
        solve = _solve_status(db, user.id, q.id)
        if status and solve != status:
            continue
        items.append(
            PracticeBankQuestionOut(
                id=q.id,
                question_code=q.question_code,
                type=q.type,  # type: ignore[arg-type]
                title=q.title,
                difficulty=q.difficulty,  # type: ignore[arg-type]
                status=solve,  # type: ignore[arg-type]
            )
        )
    # Per-student deterministic shuffle so pagination stays stable while
    # avoiding the fixed id-descending bank order.
    random.Random(user.id).shuffle(items)
    total = len(items)
    start = (page - 1) * page_size
    page_items = items[start : start + page_size]
    return PracticeBankPage(total=total, page=page, page_size=page_size, items=page_items)


@router.get("/questions/{question_id}", response_model=PracticeSoloQuestionOut)
def get_practice_question(
    question_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    question = db.get(Question, question_id)
    if question is None or question.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Question not found")
    if question.type not in PRACTICE_POOL_TYPES and question.type != "SHORT_ANSWER":
        raise HTTPException(status_code=404, detail="Question not found")
    programming = (
        public_programming(db, question.id) if question.type == "PROGRAMMING" else None
    )
    return PracticeSoloQuestionOut(
        id=question.id,
        question_code=question.question_code,
        type=question.type,  # type: ignore[arg-type]
        title=question.title,
        content=question.content,
        options=parse_options_from_content(question.content or ""),
        difficulty=question.difficulty,  # type: ignore[arg-type]
        status=_solve_status(db, user.id, question.id),  # type: ignore[arg-type]
        programming=programming,
    )


@router.post("/questions/{question_id}/run", response_model=PracticeSoloSubmitOut)
def run_practice_question(
    question_id: int,
    payload: PracticeSoloSubmitIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    question = db.get(Question, question_id)
    if question is None or question.deleted_at is not None or question.type != "PROGRAMMING":
        raise HTTPException(status_code=404, detail="Programming question not found")

    from .programming_judge import judge_practice_programming_public_only, public_judge_detail

    is_correct, detail = judge_practice_programming_public_only(
        db, question_id=question.id, submitted=payload.answer
    )
    record_submission(
        db,
        user=user,
        question_id=question.id,
        answer=payload.answer,
        is_correct=is_correct,
        judge_detail=detail,
        kind="RUN",
    )
    db.commit()
    return PracticeSoloSubmitOut(
        question_id=question.id,
        kind="RUN",
        is_correct=is_correct,
        answer=payload.answer,
        judge_detail=public_judge_detail(detail),
        status=_solve_status(db, user.id, question.id),  # type: ignore[arg-type]
        revealed=False,
    )


@router.post("/questions/{question_id}/submit", response_model=PracticeSoloSubmitOut)
def submit_practice_question(
    question_id: int,
    payload: PracticeSoloSubmitIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    question = db.get(Question, question_id)
    if question is None or question.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Question not found")
    if question.type not in (*PRACTICE_POOL_TYPES, "SHORT_ANSWER"):
        raise HTTPException(status_code=404, detail="Question not found")

    from .programming_judge import public_judge_detail

    is_correct, detail = _grade_solo(db, question, payload.answer)
    record_submission(
        db,
        user=user,
        question_id=question.id,
        answer=payload.answer,
        is_correct=is_correct,
        judge_detail=detail,
        kind="SUBMIT",
    )
    record_practice_result(
        db,
        user=user,
        question_id=question.id,
        is_correct=is_correct,
        answer=payload.answer,
    )
    db.commit()
    return PracticeSoloSubmitOut(
        question_id=question.id,
        kind="SUBMIT",
        is_correct=is_correct,
        answer=payload.answer,
        correct_answer=question.answer,
        explanation=question.explanation,
        judge_detail=(
            public_judge_detail(detail) if question.type == "PROGRAMMING" else None
        ),
        status=_solve_status(db, user.id, question.id),  # type: ignore[arg-type]
        revealed=True,
    )


@router.get(
    "/questions/{question_id}/submissions",
    response_model=list[PracticeSubmissionOut],
)
def list_question_submissions(
    question_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    from .programming_judge import public_judge_detail

    rows = db.scalars(
        select(PracticeSubmission)
        .where(
            PracticeSubmission.user_id == user.id,
            PracticeSubmission.question_id == question_id,
        )
        .order_by(PracticeSubmission.id.desc())
        .limit(50)
    ).all()
    return [
        PracticeSubmissionOut(
            id=row.id,
            question_id=row.question_id,
            kind=row.kind,  # type: ignore[arg-type]
            language=row.language,
            is_correct=row.is_correct,
            judge_detail=public_judge_detail(row.judge_detail) if row.judge_detail else None,
            created_at=row.created_at,
        )
        for row in rows
    ]


@router.get("/sessions/current", response_model=PracticeSessionDetail | None)
def get_current_practice_session(
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    existing = db.scalar(
        select(PracticeSession)
        .where(
            PracticeSession.user_id == user.id,
            PracticeSession.status == "IN_PROGRESS",
        )
        .order_by(PracticeSession.id.desc())
    )
    if existing is None:
        return None
    items = db.scalars(
        select(PracticeAnswer)
        .where(PracticeAnswer.session_id == existing.id)
        .order_by(PracticeAnswer.position)
    ).all()
    return PracticeSessionDetail(
        **summarize_session(existing).model_dump(),
        questions=[serialize_question(db, existing, item) for item in items],
        draft_answers=existing.draft_answers,
    )


@router.post("/sessions", response_model=PracticeSessionDetail, status_code=201)
def create_practice_session(
    payload: PracticeSessionCreate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)

    existing = db.scalar(
        select(PracticeSession)
        .where(
            PracticeSession.user_id == user.id,
            PracticeSession.status == "IN_PROGRESS",
        )
        .order_by(PracticeSession.id.desc())
    )
    if existing is not None:
        finish_in_progress_session(db, existing)

    query = filtered_question_query(
        db,
        user=user,
        tag_id=payload.tag_id,
        question_type=payload.question_type,
        difficulty=payload.difficulty,
        from_wrong_book=payload.from_wrong_book,
        stage_id=payload.stage_id,
        category_id=payload.category_id,
        objective_only=payload.objective_only,
    )
    pool = list(db.scalars(query).all())
    available = len(pool)
    if available == 0:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "No questions match the selected filters",
                "available_count": 0,
            },
        )
    if payload.count > available:
        raise HTTPException(
            status_code=422,
            detail={
                "message": (
                    f"Only {available} question(s) available; "
                    "cannot pad with duplicates"
                ),
                "available_count": available,
                "requested_count": payload.count,
            },
        )

    selected = random.sample(pool, payload.count)
    tag_path = None
    if payload.tag_id is not None:
        tag = db.get(Tag, payload.tag_id)
        tag_path = tag.full_path if tag else None

    feedback_mode = payload.feedback_mode
    if payload.question_type == "PROGRAMMING":
        feedback_mode = "IMMEDIATE"

    session = PracticeSession(
        user_id=user.id,
        org_id=user.org_id,
        tag_id=payload.tag_id,
        tag_path=tag_path,
        stage_id=payload.stage_id,
        category_id=payload.category_id,
        from_wrong_book=payload.from_wrong_book,
        time_limit_seconds=payload.time_limit_seconds,
        question_type=payload.question_type,
        difficulty=payload.difficulty,
        feedback_mode=feedback_mode,
        status="IN_PROGRESS",
        requested_count=payload.count,
        actual_count=len(selected),
        unanswered_count=len(selected),
    )
    db.add(session)
    db.flush()

    for index, question in enumerate(selected, start=1):
        db.add(
            PracticeAnswer(
                session_id=session.id,
                question_id=question.id,
                position=index,
                question_code=question.question_code,
                question_type=question.type,
                title=question.title,
                content=question.content,
                difficulty=question.difficulty,
                expected_answer=question.answer,
                explanation=question.explanation,
            )
        )
    db.commit()
    db.refresh(session)
    items = db.scalars(
        select(PracticeAnswer)
        .where(PracticeAnswer.session_id == session.id)
        .order_by(PracticeAnswer.position)
    ).all()
    return PracticeSessionDetail(
        **summarize_session(session).model_dump(),
        questions=[serialize_question(db, session, item) for item in items],
        draft_answers=session.draft_answers,
    )


@router.get("/sessions/{session_id}", response_model=PracticeSessionDetail)
def get_practice_session(
    session_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    session = get_owned_session(db, session_id, user)
    items = db.scalars(
        select(PracticeAnswer)
        .where(PracticeAnswer.session_id == session.id)
        .order_by(PracticeAnswer.position)
    ).all()
    return PracticeSessionDetail(
        **summarize_session(session).model_dump(),
        questions=[serialize_question(db, session, item) for item in items],
        draft_answers=session.draft_answers,
    )


@router.post("/sessions/{session_id}/draft", response_model=PracticeSessionDetail)
def save_practice_draft(
    session_id: int,
    payload: PracticeDraftIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    session = get_owned_session(db, session_id, user)
    if session.status != "IN_PROGRESS":
        raise HTTPException(status_code=409, detail="This practice session is already finished")
    session.draft_answers = payload.drafts
    db.commit()
    db.refresh(session)
    items = db.scalars(
        select(PracticeAnswer)
        .where(PracticeAnswer.session_id == session.id)
        .order_by(PracticeAnswer.position)
    ).all()
    return PracticeSessionDetail(
        **summarize_session(session).model_dump(),
        questions=[serialize_question(db, session, item) for item in items],
        draft_answers=session.draft_answers,
    )


@router.post(
    "/sessions/{session_id}/answers",
    response_model=PracticeAnswerResult,
)
def submit_practice_answer(
    session_id: int,
    payload: PracticeAnswerSubmit,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    session = get_owned_session(db, session_id, user)
    if session.status != "IN_PROGRESS":
        raise HTTPException(
            status_code=409, detail="This practice session is already finished"
        )

    item = db.scalar(
        select(PracticeAnswer).where(
            PracticeAnswer.session_id == session.id,
            PracticeAnswer.position == payload.position,
        )
    )
    if item is None:
        raise HTTPException(status_code=404, detail="Practice question not found")

    if session.feedback_mode == "IMMEDIATE" and item.is_submitted:
        raise HTTPException(
            status_code=409,
            detail="Answer already submitted; move to the next question",
        )

    live = db.get(Question, item.question_id)
    if live is None or live.deleted_at is not None:
        raise HTTPException(
            status_code=409,
            detail="Question was removed from the bank and can no longer be answered",
        )

    _, correct = grade_answer(item.question_type, item.expected_answer, payload.answer)
    item.answer = payload.answer
    item.is_submitted = True
    item.submitted_at = datetime.now(timezone.utc)
    if item.question_type == "SHORT_ANSWER":
        item.is_correct = None
        item.judge_detail = None
    elif item.question_type == "PROGRAMMING":
        from .programming_judge import judge_practice_programming

        auto_correct, detail = judge_practice_programming(
            db, question_id=item.question_id, submitted=payload.answer
        )
        item.judge_detail = detail
        item.is_correct = auto_correct
    else:
        item.is_correct = bool(correct)
        item.judge_detail = None

    record_submission(
        db,
        user=user,
        question_id=item.question_id,
        answer=payload.answer,
        is_correct=item.is_correct,
        judge_detail=item.judge_detail,
        kind="SUBMIT",
        session_id=session.id,
    )
    record_practice_result(
        db,
        user=user,
        question_id=item.question_id,
        is_correct=item.is_correct,
        answer=payload.answer,
        session_id=session.id,
    )
    recompute_stats(db, session)
    db.commit()
    db.refresh(item)

    revealed = can_reveal(session, item)
    from .programming_judge import public_judge_detail

    return PracticeAnswerResult(
        position=item.position,
        is_submitted=True,
        is_correct=item.is_correct if revealed else None,
        answer=item.answer,
        correct_answer=item.expected_answer if revealed else None,
        explanation=item.explanation if revealed else None,
        judge_detail=(
            public_judge_detail(item.judge_detail)
            if revealed and item.question_type == "PROGRAMMING"
            else None
        ),
        revealed=revealed,
    )


@router.post("/sessions/{session_id}/finish", response_model=PracticeSessionDetail)
def finish_practice_session(
    session_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    session = get_owned_session(db, session_id, user)
    if session.status == "FINISHED":
        items = db.scalars(
            select(PracticeAnswer)
            .where(PracticeAnswer.session_id == session.id)
            .order_by(PracticeAnswer.position)
        ).all()
        return PracticeSessionDetail(
            **summarize_session(session).model_dump(),
            questions=[serialize_question(db, session, item) for item in items],
            draft_answers=session.draft_answers,
        )

    finish_in_progress_session(db, session)
    db.commit()
    db.refresh(session)

    items = db.scalars(
        select(PracticeAnswer)
        .where(PracticeAnswer.session_id == session.id)
        .order_by(PracticeAnswer.position)
    ).all()
    return PracticeSessionDetail(
        **summarize_session(session).model_dump(),
        questions=[serialize_question(db, session, item) for item in items],
        draft_answers=session.draft_answers,
    )


@router.get("/history", response_model=PracticeHistoryPage)
def list_practice_history(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    base = select(PracticeSession).where(PracticeSession.user_id == user.id)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.scalars(
        base.order_by(PracticeSession.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return PracticeHistoryPage(
        total=total,
        page=page,
        page_size=page_size,
        items=[summarize_session(row) for row in rows],
    )


@router.get("/wrong-questions", response_model=WrongQuestionPage)
def list_wrong_questions(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    question_type: str | None = Query(default=None),
    difficulty: str | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    query = (
        select(PracticeWrongItem, Question)
        .join(Question, Question.id == PracticeWrongItem.question_id)
        .where(
            PracticeWrongItem.user_id == user.id,
            PracticeWrongItem.mastered_at.is_(None),
            Question.deleted_at.is_(None),
        )
        .order_by(PracticeWrongItem.last_wrong_at.desc(), PracticeWrongItem.id.desc())
    )
    if question_type:
        query = query.where(Question.type == question_type)
    if difficulty:
        query = query.where(Question.difficulty == difficulty)

    rows = list(db.execute(query).all())
    total = len(rows)
    start = (page - 1) * page_size
    page_rows = rows[start : start + page_size]

    items: list[WrongQuestionOut] = []
    for wrong, question in page_rows:
        items.append(
            WrongQuestionOut(
                question_id=question.id,
                question_code=question.question_code,
                type=question.type,  # type: ignore[arg-type]
                title=question.title,
                difficulty=question.difficulty,  # type: ignore[arg-type]
                wrong_count=wrong.wrong_count,
                last_wrong_at=wrong.last_wrong_at,
                last_session_id=wrong.last_session_id,
                last_my_answer=wrong.last_my_answer,
                correct_answer=question.answer,
                explanation=question.explanation,
                content=question.content,
                options=parse_options_from_content(question.content or ""),
            )
        )
    return WrongQuestionPage(
        total=total, page=page, page_size=page_size, items=items
    )


@router.post("/wrong-questions/{question_id}/master", status_code=204)
def master_wrong_question(
    question_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    wrong = master_wrong_item(db, user=user, question_id=question_id)
    if wrong is None:
        raise HTTPException(status_code=404, detail="Wrong question not found")
    db.commit()
    return None


FINISHED_ATTEMPT_STATUSES = ("SUBMITTED", "TIMED_OUT")


def require_finished_exam_attempt(
    db: Session, *, exam_id: int, user: User
) -> tuple[Exam, ExamAttempt]:
    exam = db.get(Exam, exam_id)
    if exam is None or exam.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Exam not found")
    attempt = db.scalar(
        select(ExamAttempt)
        .where(
            ExamAttempt.exam_id == exam_id,
            ExamAttempt.user_id == user.id,
            ExamAttempt.status.in_(FINISHED_ATTEMPT_STATUSES),
        )
        .order_by(ExamAttempt.submitted_at.desc(), ExamAttempt.id.desc())
    )
    if attempt is None:
        raise HTTPException(
            status_code=403,
            detail="Finish this exam before practicing the paper",
        )
    return exam, attempt


def load_exam_paper_live_questions(
    db: Session, exam_id: int
) -> tuple[list[PracticeExamPaperQuestionOut], list[Question]]:
    links = db.scalars(
        select(ExamQuestion)
        .where(ExamQuestion.exam_id == exam_id)
        .order_by(ExamQuestion.position)
    ).all()
    summaries: list[PracticeExamPaperQuestionOut] = []
    practiceable: list[Question] = []
    for link in links:
        question = db.get(Question, link.question_id)
        if question is None:
            summaries.append(
                PracticeExamPaperQuestionOut(
                    position=link.position,
                    question_id=link.question_id,
                    practiceable=False,
                    skip_reason="missing",
                )
            )
            continue
        if question.deleted_at is not None:
            summaries.append(
                PracticeExamPaperQuestionOut(
                    position=link.position,
                    question_id=question.id,
                    question_code=question.question_code,
                    type=question.type,  # type: ignore[arg-type]
                    title=question.title,
                    difficulty=question.difficulty,  # type: ignore[arg-type]
                    practiceable=False,
                    skip_reason="deleted",
                )
            )
            continue
        if question.type not in PRACTICE_POOL_TYPES:
            summaries.append(
                PracticeExamPaperQuestionOut(
                    position=link.position,
                    question_id=question.id,
                    question_code=question.question_code,
                    type=question.type,  # type: ignore[arg-type]
                    title=question.title,
                    difficulty=question.difficulty,  # type: ignore[arg-type]
                    practiceable=False,
                    skip_reason="unsupported_type",
                )
            )
            continue
        summaries.append(
            PracticeExamPaperQuestionOut(
                position=link.position,
                question_id=question.id,
                question_code=question.question_code,
                type=question.type,  # type: ignore[arg-type]
                title=question.title,
                difficulty=question.difficulty,  # type: ignore[arg-type]
                practiceable=True,
                skip_reason=None,
            )
        )
        practiceable.append(question)
    return summaries, practiceable


@router.get("/exam-papers", response_model=list[PracticeExamPaperOut])
def list_practice_exam_papers(
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    attempts = db.scalars(
        select(ExamAttempt)
        .where(
            ExamAttempt.user_id == user.id,
            ExamAttempt.status.in_(FINISHED_ATTEMPT_STATUSES),
        )
        .order_by(ExamAttempt.submitted_at.desc(), ExamAttempt.id.desc())
    ).all()
    seen: set[int] = set()
    items: list[PracticeExamPaperOut] = []
    for attempt in attempts:
        if attempt.exam_id in seen:
            continue
        seen.add(attempt.exam_id)
        exam = db.get(Exam, attempt.exam_id)
        if exam is None or exam.deleted_at is not None:
            continue
        summaries, practiceable = load_exam_paper_live_questions(db, exam.id)
        items.append(
            PracticeExamPaperOut(
                exam_id=exam.id,
                title=exam.title,
                duration_minutes=exam.duration_minutes,
                question_count=len(summaries),
                practiceable_count=len(practiceable),
                finished_at=attempt.submitted_at,
                attempt_status=attempt.status,  # type: ignore[arg-type]
            )
        )
    return items


@router.get("/exam-papers/{exam_id}", response_model=PracticeExamPaperDetailOut)
def get_practice_exam_paper(
    exam_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    exam, attempt = require_finished_exam_attempt(db, exam_id=exam_id, user=user)
    summaries, practiceable = load_exam_paper_live_questions(db, exam.id)
    return PracticeExamPaperDetailOut(
        exam_id=exam.id,
        title=exam.title,
        duration_minutes=exam.duration_minutes,
        finished_at=attempt.submitted_at,
        attempt_status=attempt.status,  # type: ignore[arg-type]
        questions=summaries,
        practiceable_count=len(practiceable),
        skipped_count=len(summaries) - len(practiceable),
    )


@router.post(
    "/exam-papers/{exam_id}/start",
    response_model=PracticeExamPaperStartOut,
    status_code=201,
)
def start_practice_exam_paper(
    exam_id: int,
    payload: PracticeExamPaperStartIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    exam, _attempt = require_finished_exam_attempt(db, exam_id=exam_id, user=user)
    summaries, practiceable = load_exam_paper_live_questions(db, exam.id)
    skipped = len(summaries) - len(practiceable)
    if not practiceable:
        raise HTTPException(
            status_code=409,
            detail={
                "message": "No practiceable questions remain on this paper",
                "skipped_unavailable_count": skipped,
            },
        )

    existing = db.scalar(
        select(PracticeSession)
        .where(
            PracticeSession.user_id == user.id,
            PracticeSession.status == "IN_PROGRESS",
        )
        .order_by(PracticeSession.id.desc())
    )
    if existing is not None:
        finish_in_progress_session(db, existing)

    feedback_mode = "IMMEDIATE" if payload.mode == "BRUSH" else "END"
    time_limit_seconds = payload.time_limit_seconds
    if payload.mode == "MOCK" and payload.use_exam_duration and time_limit_seconds is None:
        time_limit_seconds = max(60, int(exam.duration_minutes) * 60)

    session = PracticeSession(
        user_id=user.id,
        org_id=user.org_id,
        source_exam_id=exam.id,
        time_limit_seconds=time_limit_seconds,
        feedback_mode=feedback_mode,
        status="IN_PROGRESS",
        requested_count=len(practiceable),
        actual_count=len(practiceable),
        unanswered_count=len(practiceable),
    )
    db.add(session)
    db.flush()

    for index, question in enumerate(practiceable, start=1):
        db.add(
            PracticeAnswer(
                session_id=session.id,
                question_id=question.id,
                position=index,
                question_code=question.question_code,
                question_type=question.type,
                title=question.title,
                content=question.content,
                difficulty=question.difficulty,
                expected_answer=question.answer,
                explanation=question.explanation,
            )
        )
    db.commit()
    db.refresh(session)
    items = db.scalars(
        select(PracticeAnswer)
        .where(PracticeAnswer.session_id == session.id)
        .order_by(PracticeAnswer.position)
    ).all()
    return PracticeExamPaperStartOut(
        **summarize_session(session).model_dump(),
        questions=[serialize_question(db, session, item) for item in items],
        draft_answers=session.draft_answers,
        skipped_unavailable_count=skipped,
    )

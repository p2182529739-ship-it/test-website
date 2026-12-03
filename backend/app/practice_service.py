"""Shared helpers for practice stats, wrong-book, and submissions."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import User
from .practice_models import (
    PracticeProblemSetItem,
    PracticeProblemSetProgress,
    PracticeQuestionStat,
    PracticeSubmission,
    PracticeWrongItem,
)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _extract_language(answer: Any) -> str | None:
    if isinstance(answer, dict):
        lang = answer.get("language")
        return str(lang) if lang else None
    return None


def record_submission(
    db: Session,
    *,
    user: User,
    question_id: int,
    answer: Any,
    is_correct: bool | None,
    judge_detail: dict | list | None,
    kind: str,
    session_id: int | None = None,
) -> PracticeSubmission:
    row = PracticeSubmission(
        user_id=user.id,
        org_id=user.org_id,
        question_id=question_id,
        session_id=session_id,
        language=_extract_language(answer),
        answer=answer,
        is_correct=is_correct,
        judge_detail=judge_detail,
        kind=kind,
        created_at=utcnow(),
    )
    db.add(row)
    db.flush()
    return row


def record_practice_result(
    db: Session,
    *,
    user: User,
    question_id: int,
    is_correct: bool | None,
    answer: Any,
    session_id: int | None = None,
) -> PracticeQuestionStat:
    """Update aggregate stats + wrong-book after a formal SUBMIT (not RUN)."""
    now = utcnow()
    stat = db.scalar(
        select(PracticeQuestionStat).where(
            PracticeQuestionStat.user_id == user.id,
            PracticeQuestionStat.question_id == question_id,
        )
    )
    if stat is None:
        stat = PracticeQuestionStat(
            user_id=user.id,
            question_id=question_id,
            org_id=user.org_id,
            status="ATTEMPTED",
            attempt_count=0,
            correct_count=0,
            wrong_count=0,
        )
        db.add(stat)
        db.flush()

    if is_correct is not None:
        stat.attempt_count += 1
        stat.last_result = is_correct
        stat.last_practiced_at = now
        if is_correct:
            stat.correct_count += 1
            if stat.status != "MASTERED":
                stat.status = "SOLVED"
        else:
            stat.wrong_count += 1
            if stat.status not in ("SOLVED", "MASTERED"):
                stat.status = "ATTEMPTED"
    else:
        # Ungraded (e.g. SHORT_ANSWER / judge unavailable): still count attempt.
        stat.attempt_count += 1
        stat.last_result = None
        stat.last_practiced_at = now
        if stat.status not in ("SOLVED", "MASTERED"):
            stat.status = "ATTEMPTED"

    wrong = db.scalar(
        select(PracticeWrongItem).where(
            PracticeWrongItem.user_id == user.id,
            PracticeWrongItem.question_id == question_id,
        )
    )
    if is_correct is False:
        if wrong is None:
            wrong = PracticeWrongItem(
                user_id=user.id,
                question_id=question_id,
                org_id=user.org_id,
                wrong_count=1,
                last_wrong_at=now,
                last_session_id=session_id,
                last_my_answer=answer,
                mastered_at=None,
            )
            db.add(wrong)
        else:
            wrong.wrong_count += 1
            wrong.last_wrong_at = now
            wrong.last_session_id = session_id
            wrong.last_my_answer = answer
            wrong.mastered_at = None
    elif is_correct is True and wrong is not None and wrong.mastered_at is None:
        # Auto-master after one correct re-attempt (design N=1).
        wrong.mastered_at = now
        if stat.status == "SOLVED":
            stat.status = "MASTERED"

    db.flush()
    refresh_set_progress_for_question(db, user=user, question_id=question_id)
    return stat


def refresh_set_progress_for_question(
    db: Session, *, user: User, question_id: int
) -> None:
    """Recompute solved_count for every set that contains this question."""
    set_ids = db.scalars(
        select(PracticeProblemSetItem.set_id).where(
            PracticeProblemSetItem.question_id == question_id
        )
    ).all()
    for set_id in set_ids:
        refresh_set_progress(db, user=user, set_id=set_id)


def refresh_set_progress(db: Session, *, user: User, set_id: int) -> PracticeProblemSetProgress:
    from sqlalchemy import func

    items = list(
        db.scalars(
            select(PracticeProblemSetItem.question_id).where(
                PracticeProblemSetItem.set_id == set_id
            )
        ).all()
    )
    solved = 0
    if items:
        solved = int(
            db.scalar(
                select(func.count())
                .select_from(PracticeQuestionStat)
                .where(
                    PracticeQuestionStat.user_id == user.id,
                    PracticeQuestionStat.question_id.in_(items),
                    PracticeQuestionStat.status.in_(("SOLVED", "MASTERED")),
                )
            )
            or 0
        )
    row = db.scalar(
        select(PracticeProblemSetProgress).where(
            PracticeProblemSetProgress.set_id == set_id,
            PracticeProblemSetProgress.user_id == user.id,
        )
    )
    now = utcnow()
    if row is None:
        row = PracticeProblemSetProgress(
            set_id=set_id,
            user_id=user.id,
            solved_count=solved,
            updated_at=now,
        )
        db.add(row)
    else:
        row.solved_count = solved
        row.updated_at = now
    db.flush()
    return row


def master_wrong_item(db: Session, *, user: User, question_id: int) -> PracticeWrongItem | None:
    wrong = db.scalar(
        select(PracticeWrongItem).where(
            PracticeWrongItem.user_id == user.id,
            PracticeWrongItem.question_id == question_id,
        )
    )
    if wrong is None:
        return None
    wrong.mastered_at = utcnow()
    stat = db.scalar(
        select(PracticeQuestionStat).where(
            PracticeQuestionStat.user_id == user.id,
            PracticeQuestionStat.question_id == question_id,
        )
    )
    if stat is not None and stat.correct_count > 0:
        stat.status = "MASTERED"
    elif stat is not None:
        # Manual remove without prior AC still leaves ATTEMPTED/SOLVED as-is.
        pass
    db.flush()
    return wrong

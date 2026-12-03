"""P3.2 student practice: favorites, notes, problem sets, daily, progress."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from .db import get_db
from .models import User
from .practice_models import (
    PracticeDailyChallenge,
    PracticeDailyCompletion,
    PracticeFavorite,
    PracticeNote,
    PracticeProblemSet,
    PracticeProblemSetItem,
    PracticeProblemSetProgress,
    PracticeQuestionStat,
    PracticeSubmission,
    PracticeWrongItem,
)
from .practice_schemas import (
    PracticeDailyOut,
    PracticeFavoriteOut,
    PracticeHeatDay,
    PracticeNoteIn,
    PracticeNoteOut,
    PracticeProgressSummary,
    PracticeSetCreate,
    PracticeSetDetail,
    PracticeSetItemOut,
    PracticeSetItemsIn,
    PracticeSetStartOut,
    PracticeSetSummary,
    PracticeSetUpdate,
    PracticeTagAccuracy,
)
from .practice_service import refresh_set_progress, utcnow
from .question_models import Question, QuestionTag, Tag
from .security import current_user

router = APIRouter(prefix="/student/practice", tags=["student-practice-plan"])


def require_student(user: User) -> User:
    if user.role != "student":
        raise HTTPException(status_code=403, detail="Students only")
    return user


def _solve_status(db: Session, user_id: int, question_id: int) -> str:
    stat = db.scalar(
        select(PracticeQuestionStat).where(
            PracticeQuestionStat.user_id == user_id,
            PracticeQuestionStat.question_id == question_id,
        )
    )
    return stat.status if stat else "UNSEEN"


def _get_visible_set(db: Session, set_id: int, user: User) -> PracticeProblemSet:
    row = db.get(PracticeProblemSet, set_id)
    if row is None or row.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Problem set not found")
    if row.visibility == "PRIVATE" and row.owner_user_id != user.id:
        raise HTTPException(status_code=404, detail="Problem set not found")
    return row


def _require_set_owner(row: PracticeProblemSet, user: User) -> None:
    if row.owner_user_id != user.id:
        raise HTTPException(status_code=403, detail="Only the owner can modify this set")


def _replace_set_items(
    db: Session, set_row: PracticeProblemSet, question_ids: list[int]
) -> None:
    unique_ids: list[int] = []
    seen: set[int] = set()
    for qid in question_ids:
        if qid in seen:
            continue
        seen.add(qid)
        unique_ids.append(qid)
    if unique_ids:
        found = {
            q.id
            for q in db.scalars(
                select(Question).where(
                    Question.id.in_(unique_ids),
                    Question.deleted_at.is_(None),
                )
            ).all()
        }
        missing = [qid for qid in unique_ids if qid not in found]
        if missing:
            raise HTTPException(
                status_code=400, detail=f"Questions not found: {missing[:5]}"
            )
    from sqlalchemy import delete

    db.execute(
        delete(PracticeProblemSetItem).where(
            PracticeProblemSetItem.set_id == set_row.id
        )
    )
    for idx, qid in enumerate(unique_ids, start=1):
        db.add(
            PracticeProblemSetItem(set_id=set_row.id, question_id=qid, position=idx)
        )
    set_row.updated_at = utcnow()
    db.flush()


def _set_summary(
    db: Session, row: PracticeProblemSet, user: User
) -> PracticeSetSummary:
    item_count = int(
        db.scalar(
            select(func.count())
            .select_from(PracticeProblemSetItem)
            .where(PracticeProblemSetItem.set_id == row.id)
        )
        or 0
    )
    progress = db.scalar(
        select(PracticeProblemSetProgress).where(
            PracticeProblemSetProgress.set_id == row.id,
            PracticeProblemSetProgress.user_id == user.id,
        )
    )
    return PracticeSetSummary(
        id=row.id,
        title=row.title,
        description=row.description,
        visibility=row.visibility,  # type: ignore[arg-type]
        created_by_role=row.created_by_role,
        owner_user_id=row.owner_user_id,
        item_count=item_count,
        solved_count=progress.solved_count if progress else 0,
        created_at=row.created_at,
        updated_at=row.updated_at,
        is_owner=row.owner_user_id == user.id,
    )


def _set_detail(db: Session, row: PracticeProblemSet, user: User) -> PracticeSetDetail:
    summary = _set_summary(db, row, user)
    items = db.scalars(
        select(PracticeProblemSetItem)
        .where(PracticeProblemSetItem.set_id == row.id)
        .order_by(PracticeProblemSetItem.position)
    ).all()
    qids = [i.question_id for i in items]
    questions = {
        q.id: q
        for q in db.scalars(select(Question).where(Question.id.in_(qids or [-1]))).all()
    }
    out_items: list[PracticeSetItemOut] = []
    for item in items:
        q = questions.get(item.question_id)
        if q is None:
            continue
        out_items.append(
            PracticeSetItemOut(
                question_id=q.id,
                position=item.position,
                question_code=q.question_code,
                type=q.type,  # type: ignore[arg-type]
                title=q.title,
                difficulty=q.difficulty,  # type: ignore[arg-type]
                status=_solve_status(db, user.id, q.id),  # type: ignore[arg-type]
            )
        )
    return PracticeSetDetail(**summary.model_dump(), items=out_items)


@router.get("/favorites", response_model=list[PracticeFavoriteOut])
def list_favorites(
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    rows = db.scalars(
        select(PracticeFavorite)
        .where(PracticeFavorite.user_id == user.id)
        .order_by(PracticeFavorite.created_at.desc())
    ).all()
    out: list[PracticeFavoriteOut] = []
    for fav in rows:
        q = db.get(Question, fav.question_id)
        if q is None or q.deleted_at is not None:
            continue
        out.append(
            PracticeFavoriteOut(
                question_id=q.id,
                question_code=q.question_code,
                type=q.type,  # type: ignore[arg-type]
                title=q.title,
                difficulty=q.difficulty,  # type: ignore[arg-type]
                status=_solve_status(db, user.id, q.id),  # type: ignore[arg-type]
                created_at=fav.created_at,
            )
        )
    return out


@router.post("/favorites/{question_id}", status_code=204)
def add_favorite(
    question_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    q = db.get(Question, question_id)
    if q is None or q.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Question not found")
    existing = db.scalar(
        select(PracticeFavorite).where(
            PracticeFavorite.user_id == user.id,
            PracticeFavorite.question_id == question_id,
        )
    )
    if existing is None:
        db.add(
            PracticeFavorite(
                user_id=user.id,
                question_id=question_id,
                org_id=user.org_id,
                created_at=utcnow(),
            )
        )
        db.commit()


@router.delete("/favorites/{question_id}", status_code=204)
def remove_favorite(
    question_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    row = db.scalar(
        select(PracticeFavorite).where(
            PracticeFavorite.user_id == user.id,
            PracticeFavorite.question_id == question_id,
        )
    )
    if row is not None:
        db.delete(row)
        db.commit()


@router.get("/notes/{question_id}", response_model=PracticeNoteOut)
def get_note(
    question_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    row = db.scalar(
        select(PracticeNote).where(
            PracticeNote.user_id == user.id,
            PracticeNote.question_id == question_id,
        )
    )
    if row is None:
        return PracticeNoteOut(question_id=question_id, body="", updated_at=utcnow())
    return PracticeNoteOut(
        question_id=row.question_id, body=row.body, updated_at=row.updated_at
    )


@router.put("/notes/{question_id}", response_model=PracticeNoteOut)
def upsert_note(
    question_id: int,
    payload: PracticeNoteIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    q = db.get(Question, question_id)
    if q is None or q.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Question not found")
    row = db.scalar(
        select(PracticeNote).where(
            PracticeNote.user_id == user.id,
            PracticeNote.question_id == question_id,
        )
    )
    now = utcnow()
    if row is None:
        row = PracticeNote(
            user_id=user.id,
            question_id=question_id,
            org_id=user.org_id,
            body=payload.body,
            updated_at=now,
        )
        db.add(row)
    else:
        row.body = payload.body
        row.updated_at = now
    db.commit()
    db.refresh(row)
    return PracticeNoteOut(
        question_id=row.question_id, body=row.body, updated_at=row.updated_at
    )


@router.delete("/notes/{question_id}", status_code=204)
def delete_note(
    question_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    row = db.scalar(
        select(PracticeNote).where(
            PracticeNote.user_id == user.id,
            PracticeNote.question_id == question_id,
        )
    )
    if row is not None:
        db.delete(row)
        db.commit()


@router.get("/sets", response_model=list[PracticeSetSummary])
def list_sets(
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    rows = db.scalars(
        select(PracticeProblemSet)
        .where(
            PracticeProblemSet.org_id == user.org_id,
            or_(
                PracticeProblemSet.owner_user_id == user.id,
                PracticeProblemSet.visibility == "ORG",
            ),
        )
        .order_by(PracticeProblemSet.updated_at.desc())
    ).all()
    return [_set_summary(db, row, user) for row in rows]


@router.post("/sets", response_model=PracticeSetDetail, status_code=201)
def create_set(
    payload: PracticeSetCreate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    # Students may only create PRIVATE sets.
    visibility = "PRIVATE"
    now = utcnow()
    row = PracticeProblemSet(
        org_id=user.org_id,
        owner_user_id=user.id,
        title=payload.title.strip(),
        description=payload.description,
        visibility=visibility,
        created_by_role="student",
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    db.flush()
    _replace_set_items(db, row, payload.question_ids)
    refresh_set_progress(db, user=user, set_id=row.id)
    db.commit()
    db.refresh(row)
    return _set_detail(db, row, user)


@router.get("/sets/{set_id}", response_model=PracticeSetDetail)
def get_set(
    set_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    row = _get_visible_set(db, set_id, user)
    refresh_set_progress(db, user=user, set_id=row.id)
    db.commit()
    return _set_detail(db, row, user)


@router.patch("/sets/{set_id}", response_model=PracticeSetDetail)
def update_set(
    set_id: int,
    payload: PracticeSetUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    row = _get_visible_set(db, set_id, user)
    _require_set_owner(row, user)
    if payload.title is not None:
        row.title = payload.title.strip()
    if payload.description is not None:
        row.description = payload.description
    # Students cannot promote to ORG.
    if payload.visibility == "PRIVATE":
        row.visibility = "PRIVATE"
    row.updated_at = utcnow()
    db.commit()
    db.refresh(row)
    return _set_detail(db, row, user)


@router.delete("/sets/{set_id}", status_code=204)
def delete_set(
    set_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    row = _get_visible_set(db, set_id, user)
    _require_set_owner(row, user)
    db.delete(row)
    db.commit()


@router.put("/sets/{set_id}/items", response_model=PracticeSetDetail)
def replace_set_items(
    set_id: int,
    payload: PracticeSetItemsIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    row = _get_visible_set(db, set_id, user)
    _require_set_owner(row, user)
    _replace_set_items(db, row, payload.question_ids)
    refresh_set_progress(db, user=user, set_id=row.id)
    db.commit()
    db.refresh(row)
    return _set_detail(db, row, user)


@router.post("/sets/{set_id}/items/{question_id}", response_model=PracticeSetDetail)
def add_set_item(
    set_id: int,
    question_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    row = _get_visible_set(db, set_id, user)
    _require_set_owner(row, user)
    q = db.get(Question, question_id)
    if q is None or q.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Question not found")
    existing = db.scalar(
        select(PracticeProblemSetItem).where(
            PracticeProblemSetItem.set_id == set_id,
            PracticeProblemSetItem.question_id == question_id,
        )
    )
    if existing is None:
        max_pos = db.scalar(
            select(func.max(PracticeProblemSetItem.position)).where(
                PracticeProblemSetItem.set_id == set_id
            )
        )
        db.add(
            PracticeProblemSetItem(
                set_id=set_id,
                question_id=question_id,
                position=int(max_pos or 0) + 1,
            )
        )
        row.updated_at = utcnow()
        refresh_set_progress(db, user=user, set_id=set_id)
        db.commit()
        db.refresh(row)
    return _set_detail(db, row, user)


@router.delete("/sets/{set_id}/items/{question_id}", response_model=PracticeSetDetail)
def remove_set_item(
    set_id: int,
    question_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    row = _get_visible_set(db, set_id, user)
    _require_set_owner(row, user)
    items = db.scalars(
        select(PracticeProblemSetItem)
        .where(PracticeProblemSetItem.set_id == set_id)
        .order_by(PracticeProblemSetItem.position)
    ).all()
    kept = [i.question_id for i in items if i.question_id != question_id]
    _replace_set_items(db, row, kept)
    refresh_set_progress(db, user=user, set_id=set_id)
    db.commit()
    db.refresh(row)
    return _set_detail(db, row, user)


@router.post("/sets/{set_id}/start", response_model=PracticeSetStartOut)
def start_set(
    set_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    row = _get_visible_set(db, set_id, user)
    progress = refresh_set_progress(db, user=user, set_id=set_id)
    items = db.scalars(
        select(PracticeProblemSetItem)
        .where(PracticeProblemSetItem.set_id == set_id)
        .order_by(PracticeProblemSetItem.position)
    ).all()
    next_id: int | None = None
    for item in items:
        status = _solve_status(db, user.id, item.question_id)
        if status not in ("SOLVED", "MASTERED"):
            next_id = item.question_id
            break
    db.commit()
    return PracticeSetStartOut(
        set_id=set_id,
        next_question_id=next_id,
        solved_count=progress.solved_count,
        item_count=len(items),
        done=next_id is None and len(items) > 0,
    )


@router.get("/progress/summary", response_model=PracticeProgressSummary)
def progress_summary(
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    solved_count = int(
        db.scalar(
            select(func.count())
            .select_from(PracticeQuestionStat)
            .where(
                PracticeQuestionStat.user_id == user.id,
                PracticeQuestionStat.status.in_(("SOLVED", "MASTERED")),
            )
        )
        or 0
    )
    attempted_count = int(
        db.scalar(
            select(func.count())
            .select_from(PracticeQuestionStat)
            .where(PracticeQuestionStat.user_id == user.id)
        )
        or 0
    )
    favorite_count = int(
        db.scalar(
            select(func.count())
            .select_from(PracticeFavorite)
            .where(PracticeFavorite.user_id == user.id)
        )
        or 0
    )
    wrong_active_count = int(
        db.scalar(
            select(func.count())
            .select_from(PracticeWrongItem)
            .where(
                PracticeWrongItem.user_id == user.id,
                PracticeWrongItem.mastered_at.is_(None),
            )
        )
        or 0
    )

    today = datetime.now(timezone.utc).date()
    start = today - timedelta(days=29)
    rows = db.execute(
        select(
            func.date(PracticeSubmission.created_at).label("d"),
            func.count().label("c"),
        )
        .where(
            PracticeSubmission.user_id == user.id,
            PracticeSubmission.kind == "SUBMIT",
            PracticeSubmission.created_at
            >= datetime.combine(start, datetime.min.time(), tzinfo=timezone.utc),
        )
        .group_by(func.date(PracticeSubmission.created_at))
    ).all()
    by_day = {r.d if isinstance(r.d, date) else date.fromisoformat(str(r.d)): int(r.c) for r in rows}
    heat = [
        PracticeHeatDay(date=start + timedelta(days=i), count=by_day.get(start + timedelta(days=i), 0))
        for i in range(30)
    ]

    completion_days = {
        r
        for r in db.scalars(
            select(PracticeDailyCompletion.challenge_date).where(
                PracticeDailyCompletion.user_id == user.id,
                PracticeDailyCompletion.challenge_date >= start,
            )
        ).all()
    }
    streak = 0
    cursor = today
    for _ in range(365):
        active = by_day.get(cursor, 0) > 0 or cursor in completion_days
        if not active:
            break
        streak += 1
        cursor = cursor - timedelta(days=1)

    # Tag accuracy from question stats joined via tags.
    tag_rows = db.execute(
        select(
            Tag.id,
            Tag.name,
            func.count(PracticeQuestionStat.id),
            func.sum(
                case(
                    (PracticeQuestionStat.status.in_(("SOLVED", "MASTERED")), 1),
                    else_=0,
                )
            ),
        )
        .join(QuestionTag, QuestionTag.tag_id == Tag.id)
        .join(
            PracticeQuestionStat,
            and_(
                PracticeQuestionStat.question_id == QuestionTag.question_id,
                PracticeQuestionStat.user_id == user.id,
            ),
        )
        .where(Tag.is_active.is_(True))
        .group_by(Tag.id, Tag.name)
        .order_by(func.count(PracticeQuestionStat.id).desc())
        .limit(12)
    ).all()
    tag_accuracy: list[PracticeTagAccuracy] = []
    for tag_id, tag_name, attempts, corrects in tag_rows:
        attempts_i = int(attempts or 0)
        corrects_i = int(corrects or 0)
        tag_accuracy.append(
            PracticeTagAccuracy(
                tag_id=tag_id,
                tag_name=tag_name,
                attempt_count=attempts_i,
                correct_count=corrects_i,
                accuracy=(corrects_i / attempts_i) if attempts_i else None,
            )
        )

    return PracticeProgressSummary(
        solved_count=solved_count,
        attempted_count=attempted_count,
        favorite_count=favorite_count,
        wrong_active_count=wrong_active_count,
        streak_days=streak,
        heat=heat,
        tag_accuracy=tag_accuracy,
    )


@router.get("/daily", response_model=PracticeDailyOut)
def get_daily(
    challenge_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    day = challenge_date or datetime.now(timezone.utc).date()
    challenge = db.scalar(
        select(PracticeDailyChallenge).where(
            PracticeDailyChallenge.org_id == user.org_id,
            PracticeDailyChallenge.challenge_date == day,
        )
    )
    completed = (
        db.scalar(
            select(PracticeDailyCompletion).where(
                PracticeDailyCompletion.user_id == user.id,
                PracticeDailyCompletion.challenge_date == day,
            )
        )
        is not None
    )
    if challenge is None:
        return PracticeDailyOut(challenge_date=day, completed=completed)
    q = db.get(Question, challenge.question_id)
    if q is None or q.deleted_at is not None:
        return PracticeDailyOut(challenge_date=day, completed=completed)
    return PracticeDailyOut(
        challenge_date=day,
        question_id=q.id,
        question_code=q.question_code,
        title=q.title,
        type=q.type,  # type: ignore[arg-type]
        difficulty=q.difficulty,  # type: ignore[arg-type]
        status=_solve_status(db, user.id, q.id),  # type: ignore[arg-type]
        completed=completed,
    )


@router.post("/daily/complete", response_model=PracticeDailyOut)
def complete_daily(
    challenge_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    require_student(user)
    day = challenge_date or datetime.now(timezone.utc).date()
    challenge = db.scalar(
        select(PracticeDailyChallenge).where(
            PracticeDailyChallenge.org_id == user.org_id,
            PracticeDailyChallenge.challenge_date == day,
        )
    )
    if challenge is None:
        raise HTTPException(status_code=404, detail="No daily challenge for this date")
    existing = db.scalar(
        select(PracticeDailyCompletion).where(
            PracticeDailyCompletion.user_id == user.id,
            PracticeDailyCompletion.challenge_date == day,
        )
    )
    if existing is None:
        db.add(
            PracticeDailyCompletion(
                user_id=user.id,
                org_id=user.org_id,
                challenge_date=day,
                completed_at=utcnow(),
            )
        )
        db.commit()
    return get_daily(challenge_date=day, db=db, user=user)

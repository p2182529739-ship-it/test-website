"""Admin practice configuration: org problem sets and daily challenges (P3.2)."""

from __future__ import annotations

from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from .db import get_db
from .models import User
from .practice_models import (
    PracticeDailyChallenge,
    PracticeProblemSet,
    PracticeProblemSetItem,
)
from .practice_schemas import (
    PracticeDailyOut,
    PracticeDailyPut,
    PracticeSetCreate,
    PracticeSetDetail,
    PracticeSetItemOut,
    PracticeSetItemsIn,
    PracticeSetSummary,
    PracticeSetUpdate,
)
from .practice_service import utcnow
from .question_models import Question
from .security import require_admin

router = APIRouter(prefix="/admin/practice", tags=["admin-practice"])


def _replace_items(db: Session, set_row: PracticeProblemSet, question_ids: list[int]) -> None:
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
    db.execute(
        delete(PracticeProblemSetItem).where(PracticeProblemSetItem.set_id == set_row.id)
    )
    for idx, qid in enumerate(unique_ids, start=1):
        db.add(PracticeProblemSetItem(set_id=set_row.id, question_id=qid, position=idx))
    set_row.updated_at = utcnow()
    db.flush()


def _summary(db: Session, row: PracticeProblemSet) -> PracticeSetSummary:
    item_count = int(
        db.scalar(
            select(func.count())
            .select_from(PracticeProblemSetItem)
            .where(PracticeProblemSetItem.set_id == row.id)
        )
        or 0
    )
    return PracticeSetSummary(
        id=row.id,
        title=row.title,
        description=row.description,
        visibility=row.visibility,  # type: ignore[arg-type]
        created_by_role=row.created_by_role,
        owner_user_id=row.owner_user_id,
        item_count=item_count,
        solved_count=0,
        created_at=row.created_at,
        updated_at=row.updated_at,
        is_owner=True,
    )


def _detail(db: Session, row: PracticeProblemSet) -> PracticeSetDetail:
    summary = _summary(db, row)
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
                status="UNSEEN",
            )
        )
    return PracticeSetDetail(**summary.model_dump(), items=out_items)


@router.get("/sets", response_model=list[PracticeSetSummary])
def admin_list_sets(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    rows = db.scalars(
        select(PracticeProblemSet)
        .where(
            PracticeProblemSet.org_id == admin.org_id,
            PracticeProblemSet.created_by_role == "admin",
        )
        .order_by(PracticeProblemSet.updated_at.desc())
    ).all()
    return [_summary(db, row) for row in rows]


@router.post("/sets", response_model=PracticeSetDetail, status_code=201)
def admin_create_set(
    payload: PracticeSetCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    now = utcnow()
    row = PracticeProblemSet(
        org_id=admin.org_id,
        owner_user_id=admin.id,
        title=payload.title.strip(),
        description=payload.description,
        visibility=payload.visibility or "ORG",
        created_by_role="admin",
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    db.flush()
    _replace_items(db, row, payload.question_ids)
    db.commit()
    db.refresh(row)
    return _detail(db, row)


@router.get("/sets/{set_id}", response_model=PracticeSetDetail)
def admin_get_set(
    set_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    row = db.get(PracticeProblemSet, set_id)
    if row is None or row.org_id != admin.org_id or row.created_by_role != "admin":
        raise HTTPException(status_code=404, detail="Problem set not found")
    return _detail(db, row)


@router.patch("/sets/{set_id}", response_model=PracticeSetDetail)
def admin_update_set(
    set_id: int,
    payload: PracticeSetUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    row = db.get(PracticeProblemSet, set_id)
    if row is None or row.org_id != admin.org_id or row.created_by_role != "admin":
        raise HTTPException(status_code=404, detail="Problem set not found")
    if payload.title is not None:
        row.title = payload.title.strip()
    if payload.description is not None:
        row.description = payload.description
    if payload.visibility is not None:
        row.visibility = payload.visibility
    row.updated_at = utcnow()
    db.commit()
    db.refresh(row)
    return _detail(db, row)


@router.put("/sets/{set_id}/items", response_model=PracticeSetDetail)
def admin_replace_items(
    set_id: int,
    payload: PracticeSetItemsIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    row = db.get(PracticeProblemSet, set_id)
    if row is None or row.org_id != admin.org_id or row.created_by_role != "admin":
        raise HTTPException(status_code=404, detail="Problem set not found")
    _replace_items(db, row, payload.question_ids)
    db.commit()
    db.refresh(row)
    return _detail(db, row)


@router.delete("/sets/{set_id}", status_code=204)
def admin_delete_set(
    set_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    row = db.get(PracticeProblemSet, set_id)
    if row is None or row.org_id != admin.org_id or row.created_by_role != "admin":
        raise HTTPException(status_code=404, detail="Problem set not found")
    db.delete(row)
    db.commit()


@router.get("/daily", response_model=PracticeDailyOut)
def admin_get_daily(
    challenge_date: date | None = Query(default=None),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    day = challenge_date or datetime.now(timezone.utc).date()
    challenge = db.scalar(
        select(PracticeDailyChallenge).where(
            PracticeDailyChallenge.org_id == admin.org_id,
            PracticeDailyChallenge.challenge_date == day,
        )
    )
    if challenge is None:
        return PracticeDailyOut(challenge_date=day, completed=False)
    q = db.get(Question, challenge.question_id)
    if q is None:
        return PracticeDailyOut(challenge_date=day, completed=False)
    return PracticeDailyOut(
        challenge_date=day,
        question_id=q.id,
        question_code=q.question_code,
        title=q.title,
        type=q.type,  # type: ignore[arg-type]
        difficulty=q.difficulty,  # type: ignore[arg-type]
        status="UNSEEN",
        completed=False,
    )


@router.put("/daily", response_model=PracticeDailyOut)
def admin_put_daily(
    payload: PracticeDailyPut,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    day = payload.challenge_date or datetime.now(timezone.utc).date()
    q = db.get(Question, payload.question_id)
    if q is None or q.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Question not found")
    row = db.scalar(
        select(PracticeDailyChallenge).where(
            PracticeDailyChallenge.org_id == admin.org_id,
            PracticeDailyChallenge.challenge_date == day,
        )
    )
    if row is None:
        row = PracticeDailyChallenge(
            org_id=admin.org_id,
            challenge_date=day,
            question_id=q.id,
            created_by=admin.id,
            created_at=utcnow(),
        )
        db.add(row)
    else:
        row.question_id = q.id
        row.created_by = admin.id
    db.commit()
    return admin_get_daily(challenge_date=day, db=db, admin=admin)

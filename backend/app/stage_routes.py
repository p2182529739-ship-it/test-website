"""Learning-stage tree CRUD (independent from knowledge tags)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import get_db
from .models import User
from .question_models import LearningStage, QuestionStage
from .question_schemas import LearningStageIn, LearningStageOut
from .security import current_user, require_admin

router = APIRouter(tags=["learning-stages"])


def get_stage(db: Session, stage_id: int) -> LearningStage:
    stage = db.get(LearningStage, stage_id)
    if stage is None:
        raise HTTPException(status_code=404, detail="Learning stage not found")
    return stage


def require_stages(db: Session, ids: list[int]) -> None:
    if not ids:
        return
    stages = db.scalars(select(LearningStage).where(LearningStage.id.in_(ids))).all()
    found = {stage.id for stage in stages}
    if found != set(ids):
        raise HTTPException(status_code=422, detail="One or more stage_ids do not exist")
    inactive = [stage.full_path or stage.name for stage in stages if not stage.is_active]
    if inactive:
        raise HTTPException(
            status_code=422,
            detail=f"One or more learning stages are inactive: {', '.join(inactive)}",
        )


def ensure_sibling_name_available(
    db: Session, name: str, parent_id: int | None, exclude_id: int | None = None
) -> None:
    stmt = select(LearningStage.id).where(LearningStage.name == name)
    stmt = stmt.where(
        LearningStage.parent_id.is_(None) if parent_id is None else LearningStage.parent_id == parent_id
    )
    if exclude_id is not None:
        stmt = stmt.where(LearningStage.id != exclude_id)
    if db.scalar(stmt.limit(1)) is not None:
        raise HTTPException(status_code=409, detail="A sibling learning stage with this name already exists")


def set_stage_path(stage: LearningStage, parent: LearningStage | None) -> None:
    stage.parent_id = parent.id if parent else None
    stage.depth = (parent.depth + 1) if parent else 0
    stage.full_path = (
        f"{parent.full_path or parent.name} / {stage.name.strip()}" if parent else stage.name.strip()
    )


def sync_descendant_paths(db: Session, stage_id: int) -> None:
    descendants = db.scalars(
        select(LearningStage).where(LearningStage.parent_id == stage_id).order_by(LearningStage.id)
    ).all()
    parent = db.get(LearningStage, stage_id)
    if not parent:
        return
    for child in descendants:
        child.depth = parent.depth + 1
        child.full_path = f"{parent.full_path or parent.name} / {child.name}"
        db.flush()
        sync_descendant_paths(db, child.id)


def collect_descendant_stage_ids(db: Session, root_id: int) -> list[int]:
    result = [root_id]
    frontier = [root_id]
    while frontier:
        children = db.scalars(
            select(LearningStage.id).where(
                LearningStage.parent_id.in_(frontier),
                LearningStage.is_active.is_(True),
            )
        ).all()
        frontier = list(children)
        result.extend(frontier)
    return result


@router.post("/learning-stages", response_model=LearningStageOut, status_code=201)
def create_stage(
    payload: LearningStageIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    _ = admin
    parent = None
    if payload.parent_id is not None:
        parent = get_stage(db, payload.parent_id)
    ensure_sibling_name_available(db, payload.name.strip(), payload.parent_id)
    stage = LearningStage(
        name=payload.name.strip(),
        sort_order=payload.sort_order,
        is_active=payload.is_active,
    )
    set_stage_path(stage, parent)
    db.add(stage)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Learning stage name conflict") from exc
    db.refresh(stage)
    return stage


@router.get("/learning-stages", response_model=list[LearningStageOut])
def list_stages(
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    stmt = select(LearningStage).order_by(LearningStage.sort_order, LearningStage.id)
    if user.role != "admin":
        stmt = stmt.where(LearningStage.is_active.is_(True))
    return db.scalars(stmt).all()


@router.put("/learning-stages/{stage_id}", response_model=LearningStageOut)
def update_stage(
    stage_id: int,
    payload: LearningStageIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    _ = admin
    stage = get_stage(db, stage_id)
    parent = None
    if payload.parent_id is not None:
        if payload.parent_id == stage_id:
            raise HTTPException(status_code=422, detail="A learning stage cannot be its own parent")
        parent = get_stage(db, payload.parent_id)
        # Prevent cycles: parent cannot be a descendant of stage.
        frontier = [stage_id]
        while frontier:
            children = db.scalars(
                select(LearningStage.id).where(LearningStage.parent_id.in_(frontier))
            ).all()
            if payload.parent_id in children:
                raise HTTPException(status_code=422, detail="Cannot move a stage under its descendant")
            frontier = list(children)
    ensure_sibling_name_available(db, payload.name.strip(), payload.parent_id, exclude_id=stage_id)
    stage.name = payload.name.strip()
    stage.sort_order = payload.sort_order
    stage.is_active = payload.is_active
    set_stage_path(stage, parent)
    db.flush()
    sync_descendant_paths(db, stage.id)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Learning stage name conflict") from exc
    db.refresh(stage)
    return stage


@router.delete("/learning-stages/{stage_id}", status_code=204)
def delete_stage(
    stage_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    _ = admin
    stage = get_stage(db, stage_id)
    child_count = db.scalar(
        select(func.count()).select_from(LearningStage).where(LearningStage.parent_id == stage_id)
    ) or 0
    question_count = db.scalar(
        select(func.count()).select_from(QuestionStage).where(QuestionStage.stage_id == stage_id)
    ) or 0
    if child_count or question_count:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Learning stage is in use by {question_count} question(s) "
                f"and {child_count} child stage(s)"
            ),
        )
    db.delete(stage)
    db.commit()

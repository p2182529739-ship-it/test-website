"""Exam-category tree CRUD (independent from knowledge tags and learning stages)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .db import get_db
from .models import User
from .question_models import ExamCategory, QuestionCategory
from .question_schemas import ExamCategoryIn, ExamCategoryOut
from .security import current_user, require_admin

router = APIRouter(tags=["exam-categories"])


def get_category(db: Session, category_id: int) -> ExamCategory:
    category = db.get(ExamCategory, category_id)
    if category is None:
        raise HTTPException(status_code=404, detail="Exam category not found")
    return category


def require_categories(db: Session, ids: list[int]) -> None:
    if not ids:
        return
    categories = db.scalars(select(ExamCategory).where(ExamCategory.id.in_(ids))).all()
    found = {category.id for category in categories}
    if found != set(ids):
        raise HTTPException(status_code=422, detail="One or more category_ids do not exist")
    inactive = [category.full_path or category.name for category in categories if not category.is_active]
    if inactive:
        raise HTTPException(
            status_code=422,
            detail=f"One or more exam categories are inactive: {', '.join(inactive)}",
        )


def ensure_sibling_name_available(
    db: Session, name: str, parent_id: int | None, exclude_id: int | None = None
) -> None:
    stmt = select(ExamCategory.id).where(ExamCategory.name == name)
    stmt = stmt.where(
        ExamCategory.parent_id.is_(None) if parent_id is None else ExamCategory.parent_id == parent_id
    )
    if exclude_id is not None:
        stmt = stmt.where(ExamCategory.id != exclude_id)
    if db.scalar(stmt.limit(1)) is not None:
        raise HTTPException(status_code=409, detail="A sibling exam category with this name already exists")


def set_category_path(category: ExamCategory, parent: ExamCategory | None) -> None:
    category.parent_id = parent.id if parent else None
    category.depth = (parent.depth + 1) if parent else 0
    category.full_path = (
        f"{parent.full_path or parent.name} / {category.name.strip()}"
        if parent
        else category.name.strip()
    )


def sync_descendant_paths(db: Session, category_id: int) -> None:
    descendants = db.scalars(
        select(ExamCategory).where(ExamCategory.parent_id == category_id).order_by(ExamCategory.id)
    ).all()
    parent = db.get(ExamCategory, category_id)
    if not parent:
        return
    for child in descendants:
        child.depth = parent.depth + 1
        child.full_path = f"{parent.full_path or parent.name} / {child.name}"
        db.flush()
        sync_descendant_paths(db, child.id)


def collect_descendant_category_ids(db: Session, root_id: int) -> list[int]:
    result = [root_id]
    frontier = [root_id]
    while frontier:
        children = db.scalars(
            select(ExamCategory.id).where(
                ExamCategory.parent_id.in_(frontier),
                ExamCategory.is_active.is_(True),
            )
        ).all()
        frontier = list(children)
        result.extend(frontier)
    return result


@router.post("/exam-categories", response_model=ExamCategoryOut, status_code=201)
def create_category(
    payload: ExamCategoryIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    _ = admin
    parent = None
    if payload.parent_id is not None:
        parent = get_category(db, payload.parent_id)
    ensure_sibling_name_available(db, payload.name.strip(), payload.parent_id)
    category = ExamCategory(
        name=payload.name.strip(),
        sort_order=payload.sort_order,
        is_active=payload.is_active,
    )
    set_category_path(category, parent)
    db.add(category)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Exam category name conflict") from exc
    db.refresh(category)
    return category


@router.get("/exam-categories", response_model=list[ExamCategoryOut])
def list_categories(
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    stmt = select(ExamCategory).order_by(ExamCategory.sort_order, ExamCategory.id)
    if user.role != "admin":
        stmt = stmt.where(ExamCategory.is_active.is_(True))
    return db.scalars(stmt).all()


@router.put("/exam-categories/{category_id}", response_model=ExamCategoryOut)
def update_category(
    category_id: int,
    payload: ExamCategoryIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    _ = admin
    category = get_category(db, category_id)
    parent = None
    if payload.parent_id is not None:
        if payload.parent_id == category_id:
            raise HTTPException(status_code=422, detail="An exam category cannot be its own parent")
        parent = get_category(db, payload.parent_id)
        frontier = [category_id]
        while frontier:
            children = db.scalars(
                select(ExamCategory.id).where(ExamCategory.parent_id.in_(frontier))
            ).all()
            if payload.parent_id in children:
                raise HTTPException(
                    status_code=422, detail="Cannot move a category under its descendant"
                )
            frontier = list(children)
    ensure_sibling_name_available(db, payload.name.strip(), payload.parent_id, exclude_id=category_id)
    category.name = payload.name.strip()
    category.sort_order = payload.sort_order
    category.is_active = payload.is_active
    set_category_path(category, parent)
    db.flush()
    sync_descendant_paths(db, category.id)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="Exam category name conflict") from exc
    db.refresh(category)
    return category


@router.delete("/exam-categories/{category_id}", status_code=204)
def delete_category(
    category_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    _ = admin
    category = get_category(db, category_id)
    child_count = db.scalar(
        select(func.count()).select_from(ExamCategory).where(ExamCategory.parent_id == category_id)
    ) or 0
    question_count = db.scalar(
        select(func.count())
        .select_from(QuestionCategory)
        .where(QuestionCategory.category_id == category_id)
    ) or 0
    if child_count or question_count:
        raise HTTPException(
            status_code=409,
            detail=(
                f"Exam category is in use by {question_count} question(s) "
                f"and {child_count} child category(ies)"
            ),
        )
    db.delete(category)
    db.commit()

"""Admin announcements and org-member inbox APIs (students + admins)."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .announcement_models import Announcement, AnnouncementRead
from .db import get_db
from .models import User
from .security import current_user, require_admin

router = APIRouter(tags=["announcements"])


class AnnouncementCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=10000)


class AnnouncementOut(BaseModel):
    id: int
    org_id: int
    title: str
    content: str
    created_by: int
    created_by_name: str | None = None
    created_at: datetime
    is_read: bool | None = None


def _author_name(db: Session, user_id: int) -> str | None:
    user = db.get(User, user_id)
    if user is None:
        return None
    return user.username


def _admin_out(db: Session, row: Announcement) -> dict:
    return {
        "id": row.id,
        "org_id": row.org_id,
        "title": row.title,
        "content": row.content,
        "created_by": row.created_by,
        "created_by_name": _author_name(db, row.created_by),
        "created_at": row.created_at,
        "is_read": None,
    }


def _inbox_out(db: Session, row: Announcement, *, user_id: int, read_ids: set[int]) -> dict:
    return {
        "id": row.id,
        "org_id": row.org_id,
        "title": row.title,
        "content": row.content,
        "created_by": row.created_by,
        "created_by_name": _author_name(db, row.created_by),
        "created_at": row.created_at,
        "is_read": row.id in read_ids,
    }


def _require_org_member(user: User) -> User:
    if user.role not in {"student", "admin"}:
        raise HTTPException(status_code=403, detail="无权查看通知")
    return user


def _read_ids_for(db: Session, user_id: int) -> set[int]:
    return set(
        db.scalars(
            select(AnnouncementRead.announcement_id).where(AnnouncementRead.user_id == user_id)
        ).all()
    )


def _mark_read(db: Session, *, announcement_id: int, user_id: int) -> None:
    existing = db.scalar(
        select(AnnouncementRead).where(
            AnnouncementRead.announcement_id == announcement_id,
            AnnouncementRead.user_id == user_id,
        )
    )
    if existing is not None:
        return
    db.add(
        AnnouncementRead(
            announcement_id=announcement_id,
            user_id=user_id,
            read_at=datetime.now(timezone.utc),
        )
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()


@router.get("/admin/announcements", response_model=list[AnnouncementOut])
def list_admin_announcements(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
    limit: int = Query(default=50, ge=1, le=200),
):
    rows = db.scalars(
        select(Announcement)
        .where(Announcement.org_id == admin.org_id)
        .order_by(Announcement.created_at.desc(), Announcement.id.desc())
        .limit(limit)
    ).all()
    return [_admin_out(db, row) for row in rows]


@router.post("/admin/announcements", response_model=AnnouncementOut, status_code=201)
def create_announcement(
    payload: AnnouncementCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    title = payload.title.strip()
    content = payload.content.strip()
    if not title or not content:
        raise HTTPException(status_code=422, detail="标题和内容不能为空")
    row = Announcement(
        org_id=admin.org_id,
        title=title,
        content=content,
        created_by=admin.id,
        created_at=datetime.now(timezone.utc),
    )
    db.add(row)
    db.flush()
    # Publisher already saw it while composing; do not popup for themselves.
    db.add(
        AnnouncementRead(
            announcement_id=row.id,
            user_id=admin.id,
            read_at=datetime.now(timezone.utc),
        )
    )
    db.commit()
    db.refresh(row)
    return _admin_out(db, row)


@router.delete("/admin/announcements/{announcement_id}", status_code=204)
def delete_announcement(
    announcement_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    row = db.get(Announcement, announcement_id)
    if row is None or row.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="通知不存在")
    db.delete(row)
    db.commit()


@router.get("/me/announcements", response_model=list[AnnouncementOut])
@router.get("/student/announcements", response_model=list[AnnouncementOut], include_in_schema=False)
def list_my_announcements(
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
    limit: int = Query(default=50, ge=1, le=200),
    unread_only: bool = Query(default=False),
):
    _require_org_member(user)
    rows = db.scalars(
        select(Announcement)
        .where(Announcement.org_id == user.org_id)
        .order_by(Announcement.created_at.desc(), Announcement.id.desc())
        .limit(limit)
    ).all()
    read_ids = _read_ids_for(db, user.id)
    items = [_inbox_out(db, row, user_id=user.id, read_ids=read_ids) for row in rows]
    if unread_only:
        return [item for item in items if not item["is_read"]]
    return items


@router.get("/me/announcements/unread-count")
@router.get("/student/announcements/unread-count", include_in_schema=False)
def my_unread_count(
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    _require_org_member(user)
    total = (
        db.scalar(
            select(func.count()).select_from(Announcement).where(Announcement.org_id == user.org_id)
        )
        or 0
    )
    read = (
        db.scalar(
            select(func.count())
            .select_from(AnnouncementRead)
            .join(Announcement, Announcement.id == AnnouncementRead.announcement_id)
            .where(AnnouncementRead.user_id == user.id, Announcement.org_id == user.org_id)
        )
        or 0
    )
    return {"unread_count": max(0, int(total) - int(read))}


@router.post("/me/announcements/{announcement_id}/read", response_model=AnnouncementOut)
@router.post(
    "/student/announcements/{announcement_id}/read",
    response_model=AnnouncementOut,
    include_in_schema=False,
)
def mark_announcement_read(
    announcement_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    _require_org_member(user)
    row = db.get(Announcement, announcement_id)
    if row is None or row.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="通知不存在")
    _mark_read(db, announcement_id=announcement_id, user_id=user.id)
    return _inbox_out(db, row, user_id=user.id, read_ids={announcement_id, *_read_ids_for(db, user.id)})

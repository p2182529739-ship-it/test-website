"""Admin learning-material upload and student-facing listing/download."""

from __future__ import annotations

import mimetypes
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import get_db
from .learning_material_models import LearningMaterial
from .models import User
from .security import current_user, require_admin
from .storage import materials_dir, new_storage_key

router = APIRouter(tags=["learning-materials"])

MAX_MATERIAL_BYTES = 50 * 1024 * 1024
ALLOWED_SUFFIXES = {
    ".pdf",
    ".doc",
    ".docx",
    ".ppt",
    ".pptx",
    ".xls",
    ".xlsx",
    ".zip",
    ".txt",
    ".md",
    ".png",
    ".jpg",
    ".jpeg",
    ".gif",
    ".webp",
}


class MaterialOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    description: str | None = None
    original_name: str
    content_type: str
    size_bytes: int
    is_published: bool
    created_by: int
    created_at: datetime
    updated_at: datetime


class MaterialPage(BaseModel):
    items: list[MaterialOut]
    total: int
    page: int
    page_size: int


class MaterialPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    is_published: bool | None = None


def _suffix(name: str) -> str:
    return Path(name or "").suffix.lower()


def _content_disposition(filename: str) -> str:
    ascii_name = filename.encode("ascii", "ignore").decode("ascii") or "download"
    encoded = quote(filename)
    return f"attachment; filename=\"{ascii_name}\"; filename*=UTF-8''{encoded}"


def _material_out(row: LearningMaterial) -> MaterialOut:
    return MaterialOut.model_validate(row)


@router.get("/admin/learning-materials", response_model=MaterialPage)
def admin_list_materials(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    keyword: str | None = Query(default=None, max_length=100),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    filters = [LearningMaterial.org_id == admin.org_id]
    if keyword and keyword.strip():
        like = f"%{keyword.strip()}%"
        filters.append(
            (LearningMaterial.title.ilike(like))
            | (LearningMaterial.original_name.ilike(like))
        )
    total = db.scalar(
        select(func.count()).select_from(LearningMaterial).where(*filters)
    ) or 0
    rows = db.scalars(
        select(LearningMaterial)
        .where(*filters)
        .order_by(LearningMaterial.created_at.desc(), LearningMaterial.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return MaterialPage(
        items=[_material_out(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/admin/learning-materials", response_model=MaterialOut, status_code=201)
async def admin_upload_material(
    title: str = Form(..., min_length=1, max_length=200),
    description: str | None = Form(default=None, max_length=2000),
    is_published: bool = Form(default=True),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    original = (file.filename or "material.bin").strip() or "material.bin"
    suffix = _suffix(original)
    if suffix not in ALLOWED_SUFFIXES:
        raise HTTPException(
            status_code=422,
            detail=f"不支持的文件类型（允许 {', '.join(sorted(ALLOWED_SUFFIXES))}）",
        )
    data = await file.read()
    if not data:
        raise HTTPException(status_code=422, detail="空文件不可上传")
    if len(data) > MAX_MATERIAL_BYTES:
        raise HTTPException(
            status_code=422,
            detail=f"文件不能超过 {MAX_MATERIAL_BYTES // (1024 * 1024)}MB",
        )

    content_type = (
        file.content_type
        or mimetypes.guess_type(original)[0]
        or "application/octet-stream"
    )
    key = new_storage_key("mat", suffix)
    path = materials_dir() / key
    path.write_bytes(data)

    now = datetime.now(timezone.utc)
    row = LearningMaterial(
        org_id=admin.org_id,
        title=title.strip(),
        description=(description or "").strip() or None,
        original_name=original[:255],
        content_type=content_type[:120],
        size_bytes=len(data),
        storage_key=key,
        is_published=bool(is_published),
        created_by=admin.id,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _material_out(row)


@router.patch("/admin/learning-materials/{material_id}", response_model=MaterialOut)
def admin_patch_material(
    material_id: int,
    payload: MaterialPatch,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    row = db.get(LearningMaterial, material_id)
    if row is None or row.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="资料不存在")
    changes = payload.model_dump(exclude_unset=True)
    if "title" in changes and changes["title"] is not None:
        row.title = changes["title"].strip()
    if "description" in changes:
        desc = changes["description"]
        row.description = (desc or "").strip() or None
    if "is_published" in changes and changes["is_published"] is not None:
        row.is_published = bool(changes["is_published"])
    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return _material_out(row)


@router.delete("/admin/learning-materials/{material_id}", status_code=204)
def admin_delete_material(
    material_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    row = db.get(LearningMaterial, material_id)
    if row is None or row.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="资料不存在")
    path = materials_dir() / row.storage_key
    db.delete(row)
    db.commit()
    if path.is_file():
        path.unlink(missing_ok=True)


@router.get("/learning-materials", response_model=MaterialPage)
def student_list_materials(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """Published materials for the caller's organization (students + admins)."""
    filters = [
        LearningMaterial.org_id == user.org_id,
        LearningMaterial.is_published.is_(True),
    ]
    total = db.scalar(
        select(func.count()).select_from(LearningMaterial).where(*filters)
    ) or 0
    rows = db.scalars(
        select(LearningMaterial)
        .where(*filters)
        .order_by(LearningMaterial.created_at.desc(), LearningMaterial.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return MaterialPage(
        items=[_material_out(row) for row in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/learning-materials/{material_id}/download")
def download_material(
    material_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    row = db.get(LearningMaterial, material_id)
    if row is None or row.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="资料不存在")
    if user.role != "admin" and not row.is_published:
        raise HTTPException(status_code=404, detail="资料不存在")
    path = materials_dir() / row.storage_key
    if not path.is_file():
        raise HTTPException(status_code=404, detail="文件已丢失")
    return FileResponse(
        path,
        media_type=row.content_type or "application/octet-stream",
        filename=row.original_name,
        headers={"Content-Disposition": _content_disposition(row.original_name)},
    )

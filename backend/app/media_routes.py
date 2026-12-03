"""Question image upload and authenticated media download.

Images are stored as binary rows in `question_assets.data`. Question content
references them with a stable opaque ref `asset://{storage_key}` — never a
local filesystem path and never a same-origin-only relative path assumption.
"""

from __future__ import annotations

from datetime import datetime, timezone
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import Response
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import User
from .question_models import QuestionAsset
from .security import current_user, require_admin
from .storage import media_dir, new_storage_key

router = APIRouter(tags=["media"])


def _content_disposition(filename: str) -> str:
    """Build a latin-1-safe Content-Disposition; keep UTF-8 name via RFC 5987."""
    raw = (filename or "file").replace("\r", " ").replace("\n", " ").strip() or "file"
    ascii_name = "".join(ch if 32 <= ord(ch) < 127 and ch not in '"\\' else "_" for ch in raw)
    if not ascii_name.strip("._"):
        ascii_name = "file"
    return f"inline; filename=\"{ascii_name}\"; filename*=UTF-8''{quote(raw, safe='')}"

ALLOWED_TYPES = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "image/gif": ".gif",
    "image/webp": ".webp",
}

ASSET_REF_PREFIX = "asset://"


def asset_ref(storage_key: str) -> str:
    return f"{ASSET_REF_PREFIX}{storage_key}"


def load_asset_bytes(asset: QuestionAsset) -> bytes | None:
    if asset.data:
        return bytes(asset.data)
    # Legacy fallback: earlier P4 builds wrote only to local disk.
    path = media_dir() / asset.storage_key
    if path.is_file():
        return path.read_bytes()
    return None


@router.post("/admin/media/upload", status_code=201)
async def upload_media(
    file: UploadFile = File(...),
    question_id: int | None = None,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    content_type = (file.content_type or "").lower()
    if content_type not in ALLOWED_TYPES:
        raise HTTPException(status_code=415, detail="Only JPEG/PNG/GIF/WebP images are allowed")

    data = await file.read()
    if not data:
        raise HTTPException(status_code=422, detail="Empty file")
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"File exceeds {settings.max_upload_bytes} bytes",
        )

    suffix = ALLOWED_TYPES[content_type]
    key = new_storage_key("img", suffix)

    asset = QuestionAsset(
        question_id=question_id,
        org_id=admin.org_id,
        created_by=admin.id,
        storage_key=key,
        original_name=(file.filename or key)[:255],
        content_type=content_type,
        size_bytes=len(data),
        data=data,
        created_at=datetime.now(timezone.utc),
    )
    db.add(asset)
    db.commit()
    db.refresh(asset)
    return {
        "id": asset.id,
        "storage_key": asset.storage_key,
        # Opaque content ref for embedding in question stems (portable across hosts).
        "ref": asset_ref(asset.storage_key),
        "original_name": asset.original_name,
        "content_type": asset.content_type,
        "size_bytes": asset.size_bytes,
    }


@router.get("/media/{storage_key}")
def get_media(
    storage_key: str,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    _ = user
    if "/" in storage_key or "\\" in storage_key or ".." in storage_key:
        raise HTTPException(status_code=404, detail="Media not found")
    asset = db.query(QuestionAsset).filter(QuestionAsset.storage_key == storage_key).one_or_none()
    if asset is None:
        raise HTTPException(status_code=404, detail="Media not found")
    payload = load_asset_bytes(asset)
    if payload is None:
        raise HTTPException(status_code=404, detail="Media file missing")
    # If we only found a legacy disk copy, backfill the DB for next time.
    if asset.data is None:
        asset.data = payload
        db.commit()
    return Response(
        content=payload,
        media_type=asset.content_type or "application/octet-stream",
        headers={
            "Content-Disposition": _content_disposition(asset.original_name),
            "Cache-Control": "private, max-age=3600",
        },
    )

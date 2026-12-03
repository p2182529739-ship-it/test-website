"""Local filesystem helpers for uploads and export files."""

from __future__ import annotations

import uuid
from pathlib import Path

from .config import settings


def upload_root() -> Path:
    path = Path(settings.upload_dir)
    if not path.is_absolute():
        path = Path(__file__).resolve().parent.parent / path
    path.mkdir(parents=True, exist_ok=True)
    (path / "media").mkdir(parents=True, exist_ok=True)
    (path / "exports").mkdir(parents=True, exist_ok=True)
    (path / "materials").mkdir(parents=True, exist_ok=True)
    return path


def media_dir() -> Path:
    return upload_root() / "media"


def export_dir() -> Path:
    return upload_root() / "exports"


def materials_dir() -> Path:
    return upload_root() / "materials"


def new_storage_key(prefix: str, suffix: str = "") -> str:
    return f"{prefix}_{uuid.uuid4().hex}{suffix}"

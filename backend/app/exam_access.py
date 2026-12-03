"""Exam schedule, eligibility and access-channel helpers."""
from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .exam_models import Exam, ExamAccessChannel, ExamAssignee, ExamParticipant
from .models import User
from .org_models import ClassMember


def as_aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def hash_entry_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_entry_token() -> tuple[str, str, str]:
    raw = secrets.token_urlsafe(24)
    return raw, hash_entry_token(raw), raw[-4:]


def new_exam_code(prefix: str = "EX") -> str:
    return f"{prefix}{secrets.token_hex(3).upper()}"


def ensure_exam_schedule(exam: Exam, *, require_window: bool = False) -> None:
    starts = as_aware(exam.starts_at)
    ends = as_aware(exam.ends_at)
    if require_window and (starts is None or ends is None):
        raise HTTPException(status_code=400, detail="发布前必须设置考试开始时间和结束时间")
    if starts is not None and ends is not None and starts >= ends:
        raise HTTPException(status_code=422, detail="考试开始时间必须早于结束时间")
    # Publishing into an already-closed window makes every student hit「考试已结束」.
    if require_window and ends is not None and ends <= datetime.now(timezone.utc):
        raise HTTPException(
            status_code=422,
            detail="考试结束时间必须晚于当前时间，请调整时间窗口后再发布",
        )


def assert_exam_window_open(exam: Exam) -> None:
    now = datetime.now(timezone.utc)
    starts = as_aware(exam.starts_at)
    ends = as_aware(exam.ends_at)
    if starts is not None and now < starts:
        raise HTTPException(
            status_code=403,
            detail=f"考试尚未开始（开始时间 {starts.isoformat()}）",
        )
    if ends is not None and now >= ends:
        raise HTTPException(
            status_code=403,
            detail=f"考试已结束（截止时间 {ends.isoformat()}）",
        )


def user_is_participant(db: Session, exam_id: int, user_id: int) -> bool:
    count = db.scalar(
        select(ExamParticipant.id).where(
            ExamParticipant.exam_id == exam_id,
            ExamParticipant.user_id == user_id,
        ).limit(1)
    )
    if count is not None:
        return True
    # Empty participant snapshot keeps legacy open access for older exams.
    any_participant = db.scalar(select(ExamParticipant.id).where(ExamParticipant.exam_id == exam_id).limit(1))
    return any_participant is None


def live_assigned_class_id(db: Session, exam_id: int, user_id: int) -> int | None:
    """If the student currently belongs to a class still assigned to the exam, return that class_id."""
    return db.scalar(
        select(ExamAssignee.class_id)
        .join(ClassMember, ClassMember.class_id == ExamAssignee.class_id)
        .where(
            ExamAssignee.exam_id == exam_id,
            ExamAssignee.class_id.is_not(None),
            ClassMember.user_id == user_id,
        )
        .limit(1)
    )


def exam_still_accepts_late_class_members(exam: Exam, *, now: datetime | None = None) -> bool:
    """Late joiners of assigned classes may enter while published, active, and not past ends_at."""
    if exam.status != "PUBLISHED":
        return False
    if getattr(exam, "archive_status", "ACTIVE") == "ARCHIVED":
        return False
    moment = now or datetime.now(timezone.utc)
    ends = as_aware(exam.ends_at)
    if ends is not None and moment >= ends:
        return False
    return True


def upsert_exam_participant(
    db: Session,
    *,
    exam_id: int,
    user_id: int,
    class_id: int | None,
) -> None:
    exists = db.scalar(
        select(ExamParticipant.id).where(
            ExamParticipant.exam_id == exam_id,
            ExamParticipant.user_id == user_id,
        ).limit(1)
    )
    if exists is not None:
        return
    db.add(
        ExamParticipant(
            exam_id=exam_id,
            user_id=user_id,
            class_id=class_id,
            created_at=datetime.now(timezone.utc),
        )
    )
    db.flush()


def ensure_late_class_participant(db: Session, exam: Exam, user_id: int) -> bool:
    """
    Admit students who joined an assigned class after publish.

    Snapshot rows are never removed when someone leaves a class; this path is additive only
    while the exam window is still open.
    """
    if not exam_still_accepts_late_class_members(exam):
        return False
    class_id = live_assigned_class_id(db, exam.id, user_id)
    if class_id is None:
        return False
    upsert_exam_participant(db, exam_id=exam.id, user_id=user_id, class_id=class_id)
    return True


def assert_can_enter_exam(db: Session, exam: Exam, user: User) -> None:
    if exam.status != "PUBLISHED":
        raise HTTPException(status_code=404, detail="Exam not found")
    if getattr(exam, "archive_status", "ACTIVE") == "ARCHIVED":
        raise HTTPException(status_code=403, detail="该考试已归档，无法进入")
    if user.role != "student":
        raise HTTPException(status_code=403, detail="Only students can enter exams")
    if getattr(user, "org_id", None) is not None and exam.org_id != user.org_id:
        raise HTTPException(status_code=403, detail="无权参加该组织的考试")
    assert_exam_window_open(exam)
    if user_is_participant(db, exam.id, user.id):
        return
    if ensure_late_class_participant(db, exam, user.id):
        db.commit()
        return
    raise HTTPException(status_code=403, detail="你不在本场考试的参加名单中")


def expand_assignees_to_user_ids(db: Session, exam_id: int) -> list[tuple[int, int | None]]:
    """Return (user_id, class_id) pairs for the publish-time participant snapshot."""
    assignees = db.scalars(select(ExamAssignee).where(ExamAssignee.exam_id == exam_id)).all()
    pairs: dict[int, int | None] = {}
    for item in assignees:
        if item.user_id is not None:
            pairs.setdefault(item.user_id, item.class_id)
        elif item.class_id is not None:
            member_ids = db.scalars(
                select(ClassMember.user_id).where(ClassMember.class_id == item.class_id)
            ).all()
            for user_id in member_ids:
                pairs.setdefault(user_id, item.class_id)
    return [(user_id, class_id) for user_id, class_id in pairs.items()]


def create_access_channel(
    db: Session,
    *,
    exam_id: int,
    name: str,
    class_id: int | None,
    code_prefix: str,
) -> tuple[ExamAccessChannel, str]:
    raw_token, token_hash, token_hint = new_entry_token()
    for _ in range(8):
        code = new_exam_code(code_prefix)
        exists = db.scalar(select(ExamAccessChannel.id).where(ExamAccessChannel.exam_code == code).limit(1))
        if exists is None:
            break
    else:
        raise HTTPException(status_code=500, detail="无法生成唯一考试码")
    channel = ExamAccessChannel(
        exam_id=exam_id,
        class_id=class_id,
        name=name,
        exam_code=code,
        token_hash=token_hash,
        token_hint=token_hint,
        is_active=True,
    )
    db.add(channel)
    db.flush()
    return channel, raw_token

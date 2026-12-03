"""Feedback tickets: any user submits; supervisory admins review; chat thread for follow-ups."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .admin_access import load_admin_profile, require_supervisory_admin
from .chat_models import ChatConversation, ChatMessage
from .chat_service import (
    ensure_feedback_conversation,
    is_supervisory_user,
    message_out,
    post_message,
    require_conversation_access,
)
from .db import get_db
from .feedback_models import FeedbackTicket
from .models import User
from .org_models import Student
from .security import current_user, require_admin

router = APIRouter(tags=["feedback"])

STATUSES = {"OPEN", "FIXING", "DONE"}


class FeedbackCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=2, max_length=200)
    content: str = Field(min_length=2, max_length=5000)

    @field_validator("title", "content")
    @classmethod
    def strip_text(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("内容不能为空")
        return trimmed


class FeedbackReplyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reply: str = Field(min_length=1, max_length=5000)
    status: str = Field(default="DONE")

    @field_validator("reply")
    @classmethod
    def strip_reply(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("回复不能为空")
        return trimmed

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        status = value.strip().upper()
        if status not in STATUSES:
            raise ValueError("无效状态")
        return status


class FeedbackStatusIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    status: str

    @field_validator("status")
    @classmethod
    def validate_status(cls, value: str) -> str:
        status = value.strip().upper()
        if status not in STATUSES:
            raise ValueError("无效状态")
        return status


class FeedbackMessageIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: str = Field(min_length=1, max_length=5000)

    @field_validator("body")
    @classmethod
    def strip_body(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("消息不能为空")
        return trimmed


class FeedbackMessageOut(BaseModel):
    id: int
    conversation_id: int
    sender_id: int
    sender_username: str
    sender_display_name: str
    sender_role: str
    body: str
    created_at: datetime


class FeedbackOut(BaseModel):
    id: int
    title: str
    content: str
    status: str
    conversation_id: int | None = None
    reply: str | None = None
    replied_by: int | None = None
    replied_by_username: str | None = None
    replied_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    user_id: int
    submitter_username: str
    submitter_role: str
    submitter_real_name: str | None = None
    submitter_phone: str | None = None
    submitter_student_no: str | None = None
    submitter_account: str | None = None


def _submitter_info(db: Session, user: User) -> dict:
    info = {
        "submitter_username": user.username,
        "submitter_role": user.role,
        "submitter_real_name": None,
        "submitter_phone": None,
        "submitter_student_no": None,
        "submitter_account": None,
    }
    if user.role == "student":
        student = db.scalar(select(Student).where(Student.user_id == user.id))
        if student:
            info["submitter_real_name"] = student.real_name
            info["submitter_phone"] = student.phone
            info["submitter_student_no"] = student.student_no
    elif user.role == "admin":
        admin = load_admin_profile(db, user.id)
        if admin:
            info["submitter_account"] = admin.account
            info["submitter_real_name"] = admin.real_name
            info["submitter_phone"] = admin.phone
    return info


def _ticket_out(db: Session, ticket: FeedbackTicket) -> dict:
    user = db.get(User, ticket.user_id)
    replier = db.get(User, ticket.replied_by) if ticket.replied_by else None
    base = {
        "id": ticket.id,
        "title": ticket.title,
        "content": ticket.content,
        "status": ticket.status,
        "conversation_id": ticket.conversation_id,
        "reply": ticket.reply,
        "replied_by": ticket.replied_by,
        "replied_by_username": replier.username if replier else None,
        "replied_at": ticket.replied_at,
        "created_at": ticket.created_at,
        "updated_at": ticket.updated_at,
        "user_id": ticket.user_id,
        "submitter_username": user.username if user else "",
        "submitter_role": user.role if user else "",
        "submitter_real_name": None,
        "submitter_phone": None,
        "submitter_student_no": None,
        "submitter_account": None,
    }
    if user is not None:
        base.update(_submitter_info(db, user))
    return base


def _attach_conversation(db: Session, ticket: FeedbackTicket) -> ChatConversation:
    conv = ensure_feedback_conversation(
        db,
        org_id=ticket.org_id,
        submitter_id=ticket.user_id,
        title=ticket.title,
        existing_id=ticket.conversation_id,
    )
    if ticket.conversation_id != conv.id:
        ticket.conversation_id = conv.id
        db.flush()
    return conv


def _require_ticket_message_access(db: Session, ticket: FeedbackTicket, user: User) -> ChatConversation:
    if ticket is None:
        raise HTTPException(status_code=404, detail="反馈不存在")
    if ticket.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="反馈不存在")
    owner = ticket.user_id == user.id
    supervisory = is_supervisory_user(db, user)
    if not owner and not supervisory:
        raise HTTPException(status_code=404, detail="反馈不存在")
    conv = _attach_conversation(db, ticket)
    require_conversation_access(db, conv, user)
    return conv


@router.post("/feedback", response_model=FeedbackOut, status_code=201)
def create_feedback(
    payload: FeedbackCreateIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    now = datetime.now(timezone.utc)
    ticket = FeedbackTicket(
        org_id=user.org_id,
        user_id=user.id,
        title=payload.title,
        content=payload.content,
        status="OPEN",
        created_at=now,
        updated_at=now,
    )
    db.add(ticket)
    db.flush()
    conv = ensure_feedback_conversation(
        db,
        org_id=user.org_id,
        submitter_id=user.id,
        title=payload.title,
    )
    ticket.conversation_id = conv.id
    post_message(db, conversation=conv, sender=user, body=payload.content)
    db.commit()
    db.refresh(ticket)
    return _ticket_out(db, ticket)


@router.get("/feedback/mine", response_model=list[FeedbackOut])
def list_my_feedback(
    status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    query = select(FeedbackTicket).where(FeedbackTicket.user_id == user.id)
    if status:
        status = status.upper()
        if status not in STATUSES:
            raise HTTPException(status_code=422, detail="无效状态")
        query = query.where(FeedbackTicket.status == status)
    rows = db.scalars(query.order_by(FeedbackTicket.created_at.desc(), FeedbackTicket.id.desc())).all()
    return [_ticket_out(db, row) for row in rows]


@router.get("/feedback/{ticket_id}", response_model=FeedbackOut)
def get_my_feedback(
    ticket_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    ticket = db.get(FeedbackTicket, ticket_id)
    if ticket is None:
        raise HTTPException(status_code=404, detail="反馈不存在")
    if ticket.user_id != user.id:
        raise HTTPException(status_code=404, detail="反馈不存在")
    return _ticket_out(db, ticket)


@router.get("/feedback/{ticket_id}/messages", response_model=list[FeedbackMessageOut])
def list_feedback_messages(
    ticket_id: int,
    after_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=100, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    ticket = db.get(FeedbackTicket, ticket_id)
    conv = _require_ticket_message_access(db, ticket, user)
    query = select(ChatMessage).where(ChatMessage.conversation_id == conv.id)
    if after_id:
        query = query.where(ChatMessage.id > after_id)
    rows = db.scalars(query.order_by(ChatMessage.id.asc()).limit(limit)).all()
    db.commit()
    return [message_out(db, row) for row in rows]


@router.post(
    "/feedback/{ticket_id}/messages",
    response_model=FeedbackMessageOut,
    status_code=201,
)
def post_feedback_message(
    ticket_id: int,
    payload: FeedbackMessageIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    ticket = db.get(FeedbackTicket, ticket_id)
    conv = _require_ticket_message_access(db, ticket, user)
    msg = post_message(db, conversation=conv, sender=user, body=payload.body)
    ticket.updated_at = datetime.now(timezone.utc)
    # Keep legacy reply snapshot for supervisory responses so list views stay useful.
    if is_supervisory_user(db, user):
        ticket.reply = payload.body
        ticket.replied_by = user.id
        ticket.replied_at = msg.created_at
        if ticket.status == "OPEN":
            ticket.status = "FIXING"
    db.commit()
    db.refresh(msg)
    return message_out(db, msg)


@router.get("/admin/feedback", response_model=list[FeedbackOut])
def list_admin_feedback(
    status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    require_supervisory_admin(db, admin)
    query = select(FeedbackTicket).where(FeedbackTicket.org_id == admin.org_id)
    if status:
        status = status.upper()
        if status not in STATUSES:
            raise HTTPException(status_code=422, detail="无效状态")
        query = query.where(FeedbackTicket.status == status)
    rows = db.scalars(query.order_by(FeedbackTicket.created_at.desc(), FeedbackTicket.id.desc())).all()
    return [_ticket_out(db, row) for row in rows]


@router.get("/admin/feedback/{ticket_id}", response_model=FeedbackOut)
def get_admin_feedback(
    ticket_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    require_supervisory_admin(db, admin)
    ticket = db.get(FeedbackTicket, ticket_id)
    if ticket is None or ticket.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="反馈不存在")
    return _ticket_out(db, ticket)


@router.patch("/admin/feedback/{ticket_id}/status", response_model=FeedbackOut)
def update_feedback_status(
    ticket_id: int,
    payload: FeedbackStatusIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    require_supervisory_admin(db, admin)
    ticket = db.get(FeedbackTicket, ticket_id)
    if ticket is None or ticket.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="反馈不存在")
    ticket.status = payload.status
    ticket.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(ticket)
    return _ticket_out(db, ticket)


@router.post("/admin/feedback/{ticket_id}/reply", response_model=FeedbackOut)
def reply_feedback(
    ticket_id: int,
    payload: FeedbackReplyIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    require_supervisory_admin(db, admin)
    ticket = db.get(FeedbackTicket, ticket_id)
    if ticket is None or ticket.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="反馈不存在")
    now = datetime.now(timezone.utc)
    conv = _attach_conversation(db, ticket)
    post_message(db, conversation=conv, sender=admin, body=payload.reply)
    ticket.reply = payload.reply
    ticket.status = payload.status
    ticket.replied_by = admin.id
    ticket.replied_at = now
    ticket.updated_at = now
    db.commit()
    db.refresh(ticket)
    return _ticket_out(db, ticket)

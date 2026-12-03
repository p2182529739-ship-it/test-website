"""Org chat platform API: contacts, DMs, groups, and message threads."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from .chat_models import ChatConversation, ChatMessage, ChatParticipant
from .chat_service import (
    clear_conversation_messages_for_everyone,
    conversation_out,
    create_group_conversation,
    get_or_create_direct,
    hide_conversation_for_user,
    list_contact_rows,
    message_out,
    post_message,
    require_conversation_access,
    set_conversation_prefs,
    unhide_conversation_for_user,
    utcnow,
)
from .db import get_db
from .models import User
from .security import current_user

router = APIRouter(tags=["chat"])


class ContactOut(BaseModel):
    user_id: int
    username: str
    display_name: str
    role: str
    role_label: str
    class_id: int | None = None
    class_name: str | None = None


class ParticipantOut(BaseModel):
    user_id: int
    username: str
    display_name: str
    role: str
    role_label: str


class ConversationOut(BaseModel):
    id: int
    org_id: int
    kind: str
    subject: str | None = None
    title: str
    created_by: int | None = None
    created_at: datetime
    updated_at: datetime
    last_message_at: datetime | None = None
    last_message_preview: str | None = None
    unread_count: int = 0
    pinned: bool = False
    muted: bool = False
    participants: list[ParticipantOut]


class MessageOut(BaseModel):
    id: int
    conversation_id: int
    sender_id: int
    sender_username: str
    sender_display_name: str
    sender_role: str
    body: str
    created_at: datetime
    mention_all: bool = False
    mention_user_ids: list[int] = []


class DirectCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    peer_user_id: int = Field(ge=1)


class GroupCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    subject: str = Field(min_length=1, max_length=200)
    member_user_ids: list[int] = Field(min_length=1, max_length=49)

    @field_validator("subject")
    @classmethod
    def strip_subject(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("群聊名称不能为空")
        return trimmed

    @field_validator("member_user_ids")
    @classmethod
    def normalize_members(cls, value: list[int]) -> list[int]:
        cleaned = [int(uid) for uid in value if int(uid) >= 1]
        unique = list(dict.fromkeys(cleaned))
        if not unique:
            raise ValueError("请至少选择一位群成员")
        return unique


class ConversationPrefsIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    pinned: bool | None = None
    muted: bool | None = None


class MessageCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    body: str = Field(min_length=1, max_length=5000)
    mention_user_ids: list[int] = Field(default_factory=list, max_length=50)

    @field_validator("body")
    @classmethod
    def strip_body(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("消息不能为空")
        return trimmed

    @field_validator("mention_user_ids")
    @classmethod
    def normalize_mentions(cls, value: list[int]) -> list[int]:
        return [int(uid) for uid in dict.fromkeys(value) if int(uid) >= 1]


@router.get("/chat/contacts", response_model=list[ContactOut])
def list_contacts(
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    return list_contact_rows(db, user)


@router.get("/chat/conversations", response_model=list[ConversationOut])
def list_conversations(
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    parts = db.scalars(
        select(ChatParticipant).where(
            ChatParticipant.user_id == user.id,
            ChatParticipant.hidden_at.is_(None),
        )
    ).all()
    if not parts:
        return []
    pin_rank = {
        p.conversation_id: (p.pinned_at.timestamp() if p.pinned_at else 0) for p in parts
    }
    conv_ids = list(pin_rank.keys())
    rows = db.scalars(
        select(ChatConversation).where(
            ChatConversation.id.in_(conv_ids),
            ChatConversation.org_id == user.org_id,
        )
    ).all()
    payloads = [conversation_out(db, row, user) for row in rows]

    def sort_key(item: dict) -> tuple:
        cid = item["id"]
        return (
            0 if item.get("pinned") else 1,
            -pin_rank.get(cid, 0),
            -(item["last_message_at"].timestamp() if item.get("last_message_at") else 0),
            -cid,
        )

    payloads.sort(key=sort_key)
    return payloads


@router.post("/chat/conversations", response_model=ConversationOut, status_code=201)
def open_direct_conversation(
    payload: DirectCreateIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    peer = db.get(User, payload.peer_user_id)
    if peer is None or peer.org_id != user.org_id or not peer.is_active:
        raise HTTPException(status_code=404, detail="用户不存在")
    conv = get_or_create_direct(db, user, peer)
    db.commit()
    db.refresh(conv)
    return conversation_out(db, conv, user)


@router.post("/chat/conversations/group", response_model=ConversationOut, status_code=201)
def open_group_conversation(
    payload: GroupCreateIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    conv = create_group_conversation(
        db,
        creator=user,
        subject=payload.subject,
        member_user_ids=payload.member_user_ids,
    )
    db.commit()
    db.refresh(conv)
    return conversation_out(db, conv, user)


@router.get("/chat/conversations/{conversation_id}", response_model=ConversationOut)
def get_conversation(
    conversation_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    conv = db.get(ChatConversation, conversation_id)
    if conv is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    require_conversation_access(db, conv, user)
    unhide_conversation_for_user(db, conversation_id=conversation_id, user_id=user.id)
    db.commit()
    return conversation_out(db, conv, user)


@router.patch("/chat/conversations/{conversation_id}/prefs", response_model=ConversationOut)
def update_conversation_prefs(
    conversation_id: int,
    payload: ConversationPrefsIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    if payload.pinned is None and payload.muted is None:
        raise HTTPException(status_code=422, detail="请指定置顶或免打扰设置")
    conv = db.get(ChatConversation, conversation_id)
    if conv is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    require_conversation_access(db, conv, user)
    set_conversation_prefs(
        db,
        conversation_id=conversation_id,
        user_id=user.id,
        pinned=payload.pinned,
        muted=payload.muted,
    )
    db.commit()
    db.refresh(conv)
    return conversation_out(db, conv, user)


@router.delete("/chat/conversations/{conversation_id}", status_code=204)
def remove_conversation(
    conversation_id: int,
    mode: str = Query(default="hide", pattern="^(hide|clear_messages)$"),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    """hide: unilateral list remove. clear_messages: wipe history for everyone + hide for self."""
    conv = db.get(ChatConversation, conversation_id)
    if conv is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    require_conversation_access(db, conv, user)
    if mode == "clear_messages":
        clear_conversation_messages_for_everyone(
            db, conversation=conv, actor_id=user.id
        )
    hide_conversation_for_user(db, conversation_id=conversation_id, user_id=user.id)
    db.commit()
    return None


@router.get("/chat/conversations/{conversation_id}/messages", response_model=list[MessageOut])
def list_messages(
    conversation_id: int,
    after_id: int | None = Query(default=None, ge=1),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    conv = db.get(ChatConversation, conversation_id)
    if conv is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    require_conversation_access(db, conv, user)
    query = select(ChatMessage).where(
        ChatMessage.conversation_id == conversation_id,
        ChatMessage.deleted_at.is_(None),
    )
    if after_id:
        query = query.where(ChatMessage.id > after_id)
    rows = db.scalars(query.order_by(ChatMessage.id.asc()).limit(limit)).all()
    db.commit()
    return [message_out(db, row) for row in rows]


@router.post(
    "/chat/conversations/{conversation_id}/messages",
    response_model=MessageOut,
    status_code=201,
)
def send_message(
    conversation_id: int,
    payload: MessageCreateIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    conv = db.get(ChatConversation, conversation_id)
    if conv is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    require_conversation_access(db, conv, user)
    msg = post_message(
        db,
        conversation=conv,
        sender=user,
        body=payload.body,
        mention_user_ids=payload.mention_user_ids,
    )
    db.commit()
    db.refresh(msg)
    return message_out(db, msg)


@router.post("/chat/conversations/{conversation_id}/read", status_code=204)
def mark_read(
    conversation_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    conv = db.get(ChatConversation, conversation_id)
    if conv is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    require_conversation_access(db, conv, user)
    part = db.scalar(
        select(ChatParticipant).where(
            ChatParticipant.conversation_id == conversation_id,
            ChatParticipant.user_id == user.id,
        )
    )
    if part is not None:
        part.last_read_at = utcnow()
        db.commit()
    return None

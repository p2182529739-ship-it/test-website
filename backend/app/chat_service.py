"""Shared helpers for org-scoped chat conversations."""

from __future__ import annotations

import re
from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .admin_access import load_admin_profile, user_hidden_from_ui
from .chat_models import ChatConversation, ChatMessage, ChatParticipant
from .models import Admin, Department, User
from .org_models import Student


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def list_supervisory_user_ids(db: Session, org_id: int) -> list[int]:
    rows = db.scalars(
        select(User.id)
        .join(Admin, Admin.user_id == User.id)
        .join(Department, Department.id == Admin.department_id)
        .where(
            User.org_id == org_id,
            User.is_active.is_(True),
            Admin.status == "APPROVED",
            Admin.hide_from_ui.is_(False),
            Department.is_supervisory.is_(True),
        )
    ).all()
    return list(rows)


def display_name_for(db: Session, user: User) -> str:
    if user.role == "student":
        student = db.scalar(select(Student).where(Student.user_id == user.id))
        if student and student.real_name:
            return student.real_name
    elif user.role == "admin":
        admin = load_admin_profile(db, user.id)
        if admin and admin.real_name:
            return admin.real_name
    return user.username


def role_label(user: User, db: Session) -> str:
    if user.role == "student":
        return "学生"
    profile = load_admin_profile(db, user.id)
    if profile and profile.department and profile.department.is_supervisory:
        return "主管部门"
    if profile and profile.department:
        return profile.department.name or "管理员"
    return "管理员"


def ensure_participant(db: Session, conversation_id: int, user_id: int) -> ChatParticipant:
    existing = db.scalar(
        select(ChatParticipant).where(
            ChatParticipant.conversation_id == conversation_id,
            ChatParticipant.user_id == user_id,
        )
    )
    if existing:
        return existing
    row = ChatParticipant(
        conversation_id=conversation_id,
        user_id=user_id,
        joined_at=utcnow(),
        hidden_at=None,
    )
    db.add(row)
    db.flush()
    return row


def get_participant(
    db: Session, conversation_id: int, user_id: int
) -> ChatParticipant | None:
    return db.scalar(
        select(ChatParticipant).where(
            ChatParticipant.conversation_id == conversation_id,
            ChatParticipant.user_id == user_id,
        )
    )


def hide_conversation_for_user(
    db: Session, *, conversation_id: int, user_id: int
) -> ChatParticipant:
    """Unilateral soft-delete: remove from this user's list only."""
    part = get_participant(db, conversation_id, user_id)
    if part is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    part.hidden_at = utcnow()
    db.flush()
    return part


def unhide_conversation_for_user(
    db: Session, *, conversation_id: int, user_id: int
) -> None:
    part = get_participant(db, conversation_id, user_id)
    if part is not None and part.hidden_at is not None:
        part.hidden_at = None
        db.flush()


def unhide_all_participants(db: Session, conversation_id: int) -> None:
    """New activity brings the thread back for everyone who had hidden it."""
    rows = db.scalars(
        select(ChatParticipant).where(
            ChatParticipant.conversation_id == conversation_id,
            ChatParticipant.hidden_at.is_not(None),
        )
    ).all()
    if not rows:
        return
    for row in rows:
        row.hidden_at = None
    db.flush()


def set_conversation_prefs(
    db: Session,
    *,
    conversation_id: int,
    user_id: int,
    pinned: bool | None = None,
    muted: bool | None = None,
) -> ChatParticipant:
    part = get_participant(db, conversation_id, user_id)
    if part is None:
        raise HTTPException(status_code=404, detail="会话不存在")
    now = utcnow()
    if pinned is not None:
        part.pinned_at = now if pinned else None
    if muted is not None:
        part.muted_at = now if muted else None
    db.flush()
    return part


def clear_conversation_messages_for_everyone(
    db: Session,
    *,
    conversation: ChatConversation,
    actor_id: int,
) -> int:
    """Soft-delete all visible messages so both sides lose the history."""
    now = utcnow()
    rows = db.scalars(
        select(ChatMessage).where(
            ChatMessage.conversation_id == conversation.id,
            ChatMessage.deleted_at.is_(None),
        )
    ).all()
    for msg in rows:
        msg.deleted_at = now
        msg.deleted_by = actor_id
    conversation.last_message_at = None
    conversation.updated_at = now
    db.flush()
    return len(rows)


def create_group_conversation(
    db: Session,
    *,
    creator: User,
    subject: str,
    member_user_ids: list[int],
) -> ChatConversation:
    title = subject.strip()
    if not title:
        raise HTTPException(status_code=422, detail="群聊名称不能为空")
    if len(title) > 200:
        raise HTTPException(status_code=422, detail="群聊名称过长")

    unique_ids = [uid for uid in dict.fromkeys(member_user_ids) if uid != creator.id]
    if len(unique_ids) < 1:
        raise HTTPException(status_code=422, detail="请至少选择一位群成员")
    if len(unique_ids) > 49:
        raise HTTPException(status_code=422, detail="群成员过多（含自己最多 50 人）")

    members: list[User] = []
    for uid in unique_ids:
        peer = db.get(User, uid)
        if peer is None or peer.org_id != creator.org_id or not peer.is_active:
            raise HTTPException(status_code=404, detail=f"用户不存在: {uid}")
        if peer.role == "admin":
            profile = load_admin_profile(db, peer.id)
            if profile is None or profile.status != "APPROVED":
                raise HTTPException(status_code=404, detail=f"用户不存在: {uid}")
        members.append(peer)

    conv = create_conversation(
        db,
        org_id=creator.org_id,
        kind="GROUP",
        created_by=creator.id,
        participant_ids=[creator.id, *[m.id for m in members]],
        subject=title,
    )
    return conv


def add_participants(db: Session, conversation_id: int, user_ids: list[int]) -> None:
    for uid in dict.fromkeys(user_ids):
        ensure_participant(db, conversation_id, uid)


def create_conversation(
    db: Session,
    *,
    org_id: int,
    kind: str,
    created_by: int | None,
    participant_ids: list[int],
    subject: str | None = None,
) -> ChatConversation:
    now = utcnow()
    conv = ChatConversation(
        org_id=org_id,
        kind=kind,
        subject=subject,
        created_by=created_by,
        created_at=now,
        updated_at=now,
        last_message_at=None,
    )
    db.add(conv)
    db.flush()
    add_participants(db, conv.id, participant_ids)
    return conv


_MENTION_ALL_RE = re.compile(r"(?<!\w)@(?:所有人|all)(?!\w)", flags=re.IGNORECASE)


def body_mentions_everyone(text: str) -> bool:
    """Detect @所有人 / @all as a standalone mention token."""
    return bool(_MENTION_ALL_RE.search(text))


def post_message(
    db: Session,
    *,
    conversation: ChatConversation,
    sender: User,
    body: str,
    mention_user_ids: list[int] | None = None,
) -> ChatMessage:
    text = body.strip()
    if not text:
        raise HTTPException(status_code=422, detail="消息不能为空")
    if len(text) > 5000:
        raise HTTPException(status_code=422, detail="消息过长")
    now = utcnow()
    ensure_participant(db, conversation.id, sender.id)
    mention_all = body_mentions_everyone(text)
    members = participant_user_ids(db, conversation.id)
    cleaned_mentions: list[int] = []
    if mention_user_ids:
        for uid in dict.fromkeys(int(x) for x in mention_user_ids):
            if uid == sender.id:
                continue
            if uid not in members:
                raise HTTPException(status_code=422, detail="只能@当前会话成员")
            cleaned_mentions.append(uid)
    msg = ChatMessage(
        conversation_id=conversation.id,
        sender_id=sender.id,
        body=text,
        created_at=now,
        mention_all=mention_all,
        mention_user_ids=cleaned_mentions or None,
    )
    db.add(msg)
    conversation.last_message_at = now
    conversation.updated_at = now
    # Peer (and self) who soft-deleted the chat should see new activity again.
    unhide_all_participants(db, conversation.id)
    db.flush()
    return msg


def participant_user_ids(db: Session, conversation_id: int) -> set[int]:
    rows = db.scalars(
        select(ChatParticipant.user_id).where(ChatParticipant.conversation_id == conversation_id)
    ).all()
    return set(rows)


def is_participant(db: Session, conversation_id: int, user_id: int) -> bool:
    return (
        db.scalar(
            select(ChatParticipant.id).where(
                ChatParticipant.conversation_id == conversation_id,
                ChatParticipant.user_id == user_id,
            )
        )
        is not None
    )


def is_supervisory_user(db: Session, user: User) -> bool:
    if user.role != "admin":
        return False
    profile = load_admin_profile(db, user.id)
    return bool(profile and profile.department and profile.department.is_supervisory)


def require_conversation_access(db: Session, conversation: ChatConversation, user: User) -> None:
    if conversation.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="会话不存在")
    if is_participant(db, conversation.id, user.id):
        return
    # Supervisory admins may join FEEDBACK threads in their org.
    if conversation.kind == "FEEDBACK" and is_supervisory_user(db, user):
        ensure_participant(db, conversation.id, user.id)
        return
    raise HTTPException(status_code=404, detail="会话不存在")


def find_direct_conversation(db: Session, org_id: int, user_a: int, user_b: int) -> ChatConversation | None:
    """Return an existing DIRECT conversation with exactly these two participants."""
    pair = {user_a, user_b}
    both = (
        select(ChatParticipant.conversation_id)
        .where(ChatParticipant.user_id.in_(pair))
        .group_by(ChatParticipant.conversation_id)
        .having(func.count(func.distinct(ChatParticipant.user_id)) == 2)
    )
    candidates = db.scalars(
        select(ChatConversation).where(
            ChatConversation.org_id == org_id,
            ChatConversation.kind == "DIRECT",
            ChatConversation.id.in_(both),
        )
    ).all()
    for conv in candidates:
        if participant_user_ids(db, conv.id) == pair:
            return conv
    return None


def get_or_create_direct(db: Session, user: User, peer: User) -> ChatConversation:
    if user.id == peer.id:
        raise HTTPException(status_code=422, detail="不能与自己发起会话")
    if user.org_id != peer.org_id:
        raise HTTPException(status_code=404, detail="用户不存在")
    if not peer.is_active:
        raise HTTPException(status_code=404, detail="用户不存在")
    existing = find_direct_conversation(db, user.org_id, user.id, peer.id)
    if existing:
        # Re-opening a DM restores it on the caller's list only.
        unhide_conversation_for_user(db, conversation_id=existing.id, user_id=user.id)
        return existing
    return create_conversation(
        db,
        org_id=user.org_id,
        kind="DIRECT",
        created_by=user.id,
        participant_ids=[user.id, peer.id],
        subject=None,
    )


def message_out(db: Session, msg: ChatMessage) -> dict:
    sender = db.get(User, msg.sender_id)
    return {
        "id": msg.id,
        "conversation_id": msg.conversation_id,
        "sender_id": msg.sender_id,
        "sender_username": sender.username if sender else "",
        "sender_display_name": display_name_for(db, sender) if sender else "",
        "sender_role": sender.role if sender else "",
        "body": msg.body,
        "created_at": msg.created_at,
        "mention_all": bool(msg.mention_all),
        "mention_user_ids": list(msg.mention_user_ids or []),
    }


def conversation_out(db: Session, conv: ChatConversation, viewer: User) -> dict:
    members = db.scalars(
        select(ChatParticipant).where(ChatParticipant.conversation_id == conv.id)
    ).all()
    participants = []
    peer_names: list[str] = []
    for member in members:
        u = db.get(User, member.user_id)
        if u is None:
            continue
        # Hidden supervisory accounts stay invisible to everyone except themselves.
        if user_hidden_from_ui(db, u) and u.id != viewer.id:
            continue
        name = display_name_for(db, u)
        participants.append(
            {
                "user_id": u.id,
                "username": u.username,
                "display_name": name,
                "role": u.role,
                "role_label": role_label(u, db),
            }
        )
        if u.id != viewer.id:
            peer_names.append(name)

    last_msg = db.scalar(
        select(ChatMessage)
        .where(
            ChatMessage.conversation_id == conv.id,
            ChatMessage.deleted_at.is_(None),
        )
        .order_by(ChatMessage.created_at.desc(), ChatMessage.id.desc())
        .limit(1)
    )
    title = conv.subject
    if not title:
        title = "、".join(peer_names) if peer_names else "会话"

    my_part = next((m for m in members if m.user_id == viewer.id), None)
    unread = 0
    pinned = False
    muted = False
    if my_part is not None:
        pinned = my_part.pinned_at is not None
        muted = my_part.muted_at is not None
        unread_q = select(func.count()).select_from(ChatMessage).where(
            ChatMessage.conversation_id == conv.id,
            ChatMessage.sender_id != viewer.id,
            ChatMessage.deleted_at.is_(None),
        )
        if my_part.last_read_at is not None:
            unread_q = unread_q.where(ChatMessage.created_at > my_part.last_read_at)
        # DND still surfaces @所有人 / @me so members are not missed.
        if muted:
            candidate_filters = [
                ChatMessage.conversation_id == conv.id,
                ChatMessage.sender_id != viewer.id,
                ChatMessage.deleted_at.is_(None),
            ]
            if my_part.last_read_at is not None:
                candidate_filters.append(ChatMessage.created_at > my_part.last_read_at)
            rows = db.scalars(
                select(ChatMessage)
                .where(*candidate_filters)
                .order_by(ChatMessage.id.desc())
                .limit(200)
            ).all()
            unread = sum(
                1
                for row in rows
                if row.mention_all or viewer.id in (row.mention_user_ids or [])
            )
        else:
            unread = int(db.scalar(unread_q) or 0)

    return {
        "id": conv.id,
        "org_id": conv.org_id,
        "kind": conv.kind,
        "subject": conv.subject,
        "title": title,
        "created_by": conv.created_by,
        "created_at": conv.created_at,
        "updated_at": conv.updated_at,
        "last_message_at": conv.last_message_at,
        "last_message_preview": (last_msg.body[:120] if last_msg else None),
        "unread_count": unread,
        "pinned": pinned,
        "muted": muted,
        "participants": participants,
    }


def list_contact_rows(db: Session, viewer: User) -> list[dict]:
    """Same-org directory: students ↔ admins ↔ peers (MVP 互通)."""
    from .org_models import ClassRoom

    users = db.scalars(
        select(User).where(
            User.org_id == viewer.org_id,
            User.is_active.is_(True),
            User.id != viewer.id,
        )
    ).all()
    student_rows = {
        s.user_id: s
        for s in db.scalars(
            select(Student).where(Student.user_id.in_([u.id for u in users] or [-1]))
        ).all()
    }
    class_ids = {s.class_id for s in student_rows.values() if s.class_id}
    rooms = {
        room.id: room
        for room in db.scalars(select(ClassRoom).where(ClassRoom.id.in_(class_ids or {-1}))).all()
    }
    rows = []
    for u in users:
        # Skip pending admins (inactive already filtered); still skip non-approved admin profiles.
        if u.role == "admin":
            profile = load_admin_profile(db, u.id)
            if profile is None or profile.status != "APPROVED":
                continue
            if profile.hide_from_ui:
                continue
        student = student_rows.get(u.id)
        class_id = student.class_id if student else None
        class_name = rooms[class_id].name if class_id and class_id in rooms else None
        rows.append(
            {
                "user_id": u.id,
                "username": u.username,
                "display_name": display_name_for(db, u),
                "role": u.role,
                "role_label": role_label(u, db),
                "class_id": class_id,
                "class_name": class_name,
            }
        )
    rows.sort(
        key=lambda r: (
            0 if r["role"] == "admin" else 1,
            r.get("class_name") or "",
            r["display_name"],
            r["username"],
        )
    )
    return rows


def ensure_feedback_conversation(
    db: Session,
    *,
    org_id: int,
    submitter_id: int,
    title: str,
    existing_id: int | None = None,
) -> ChatConversation:
    if existing_id:
        conv = db.get(ChatConversation, existing_id)
        if conv is not None:
            add_participants(
                db,
                conv.id,
                [submitter_id, *list_supervisory_user_ids(db, org_id)],
            )
            return conv
    participant_ids = [submitter_id, *list_supervisory_user_ids(db, org_id)]
    return create_conversation(
        db,
        org_id=org_id,
        kind="FEEDBACK",
        created_by=submitter_id,
        participant_ids=participant_ids,
        subject=title[:200],
    )

"""Chat platform MVP: contacts, DMs, and feedback-linked threads."""

from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import chat_models, feedback_models  # noqa: F401
from app.chat_routes import router as chat_router
from app.db import Base, get_db
from app.feedback_routes import router as feedback_router
from app.models import Admin, Department, User
from app.org_models import Organization
from app.security import current_user, hash_password, require_admin


def _setup():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        db.add(Organization(id=1, name="默认组织"))
        db.add_all(
            [
                Department(
                    id=1,
                    code="SUPERVISORY",
                    name="主管部门",
                    is_supervisory=True,
                    is_system=True,
                    is_active=True,
                    sort_order=1,
                ),
                Department(
                    id=2,
                    code="INSTRUCTOR",
                    name="讲师部门",
                    is_supervisory=False,
                    is_system=True,
                    is_active=True,
                    sort_order=2,
                ),
            ]
        )
        boss = User(
            username="china",
            email="china@example.com",
            password_hash=hash_password("password123"),
            role="admin",
            org_id=1,
            is_active=True,
        )
        teacher = User(
            username="teacher1",
            email="teacher1@example.com",
            password_hash=hash_password("password123"),
            role="admin",
            org_id=1,
            is_active=True,
        )
        student = User(
            username="stu1",
            email="stu1@example.com",
            password_hash=hash_password("password123"),
            role="student",
            org_id=1,
            is_active=True,
        )
        db.add_all([boss, teacher, student])
        db.flush()
        now = datetime.now(timezone.utc)
        db.add(
            Admin(
                user_id=boss.id,
                account="china",
                real_name="主管",
                phone="13800000001",
                id_card="110101199001011234",
                department_id=1,
                status="APPROVED",
                created_at=now,
            )
        )
        db.add(
            Admin(
                user_id=teacher.id,
                account="teacher1",
                real_name="讲师",
                phone="13800000002",
                id_card="110101199001011235",
                department_id=2,
                status="APPROVED",
                created_at=now,
            )
        )
        db.commit()

    app = FastAPI()
    app.include_router(chat_router, prefix="/api")
    app.include_router(feedback_router, prefix="/api")

    def override_db():
        with TestingSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    return app, TestingSession, engine


def test_student_teacher_supervisory_can_dm_and_feedback_thread():
    app, TestingSession, engine = _setup()
    client = TestClient(app)

    def as_student():
        with TestingSession() as db:
            return db.scalar(select(User).where(User.username == "stu1"))

    def as_teacher():
        with TestingSession() as db:
            return db.scalar(select(User).where(User.username == "teacher1"))

    def as_china():
        with TestingSession() as db:
            return db.scalar(select(User).where(User.username == "china"))

    app.dependency_overrides[current_user] = as_student
    contacts = client.get("/api/chat/contacts")
    assert contacts.status_code == 200
    usernames = {row["username"] for row in contacts.json()}
    assert "teacher1" in usernames
    assert "china" in usernames

    with TestingSession() as db:
        teacher_id = db.scalar(select(User.id).where(User.username == "teacher1"))
        boss_id = db.scalar(select(User.id).where(User.username == "china"))

    opened = client.post("/api/chat/conversations", json={"peer_user_id": teacher_id})
    assert opened.status_code == 201, opened.text
    conv_id = opened.json()["id"]
    assert opened.json()["kind"] == "DIRECT"

    sent = client.post(
        f"/api/chat/conversations/{conv_id}/messages",
        json={"body": "老师，考试入口打不开"},
    )
    assert sent.status_code == 201, sent.text

    app.dependency_overrides[current_user] = as_teacher
    app.dependency_overrides[require_admin] = as_teacher
    teacher_msgs = client.get(f"/api/chat/conversations/{conv_id}/messages")
    assert teacher_msgs.status_code == 200
    assert teacher_msgs.json()[0]["body"] == "老师，考试入口打不开"
    reply = client.post(
        f"/api/chat/conversations/{conv_id}/messages",
        json={"body": "我帮你看一下，也可直接反馈给主管部门"},
    )
    assert reply.status_code == 201

    # Teacher submits feedback to supervisory.
    ticket = client.post(
        "/api/feedback",
        json={"title": "入口异常", "content": "多名学生反馈考试入口 502"},
    )
    assert ticket.status_code == 201, ticket.text
    ticket_id = ticket.json()["id"]
    assert ticket.json()["conversation_id"] is not None

    thread = client.get(f"/api/feedback/{ticket_id}/messages")
    assert thread.status_code == 200
    assert len(thread.json()) == 1
    assert "502" in thread.json()[0]["body"]

    app.dependency_overrides[current_user] = as_china
    app.dependency_overrides[require_admin] = as_china
    admin_list = client.get("/api/admin/feedback")
    assert admin_list.status_code == 200
    assert any(row["id"] == ticket_id for row in admin_list.json())

    follow = client.post(
        f"/api/feedback/{ticket_id}/messages",
        json={"body": "已扩容网关，请再试"},
    )
    assert follow.status_code == 201, follow.text

    app.dependency_overrides[current_user] = as_teacher
    after = client.get(f"/api/feedback/{ticket_id}/messages")
    assert after.status_code == 200
    assert len(after.json()) == 2
    assert after.json()[-1]["body"] == "已扩容网关，请再试"

    # Student can also DM supervisory.
    app.dependency_overrides[current_user] = as_student
    boss_dm = client.post("/api/chat/conversations", json={"peer_user_id": boss_id})
    assert boss_dm.status_code == 201
    assert boss_dm.json()["kind"] == "DIRECT"

    engine.dispose()


def test_hide_conversation_is_unilateral():
    app, TestingSession, engine = _setup()
    client = TestClient(app)

    def as_student():
        with TestingSession() as db:
            return db.scalar(select(User).where(User.username == "stu1"))

    def as_teacher():
        with TestingSession() as db:
            return db.scalar(select(User).where(User.username == "teacher1"))

    with TestingSession() as db:
        teacher_id = db.scalar(select(User.id).where(User.username == "teacher1"))

    app.dependency_overrides[current_user] = as_student
    opened = client.post("/api/chat/conversations", json={"peer_user_id": teacher_id})
    assert opened.status_code == 201
    conv_id = opened.json()["id"]
    assert (
        client.post(
            f"/api/chat/conversations/{conv_id}/messages",
            json={"body": "你好"},
        ).status_code
        == 201
    )

    hidden = client.delete(f"/api/chat/conversations/{conv_id}?mode=hide")
    assert hidden.status_code == 204
    mine = client.get("/api/chat/conversations")
    assert mine.status_code == 200
    assert all(row["id"] != conv_id for row in mine.json())

    # Peer still sees the conversation and history.
    app.dependency_overrides[current_user] = as_teacher
    peer_list = client.get("/api/chat/conversations")
    assert peer_list.status_code == 200
    assert any(row["id"] == conv_id for row in peer_list.json())
    peer_msgs = client.get(f"/api/chat/conversations/{conv_id}/messages")
    assert peer_msgs.status_code == 200
    assert peer_msgs.json()[0]["body"] == "你好"

    # Peer reply brings it back for the student.
    assert (
        client.post(
            f"/api/chat/conversations/{conv_id}/messages",
            json={"body": "收到"},
        ).status_code
        == 201
    )
    app.dependency_overrides[current_user] = as_student
    restored = client.get("/api/chat/conversations")
    assert any(row["id"] == conv_id for row in restored.json())

    engine.dispose()


def test_pin_mute_clear_messages_and_group_chat():
    app, TestingSession, engine = _setup()
    client = TestClient(app)

    def as_student():
        with TestingSession() as db:
            return db.scalar(select(User).where(User.username == "stu1"))

    def as_teacher():
        with TestingSession() as db:
            return db.scalar(select(User).where(User.username == "teacher1"))

    def as_china():
        with TestingSession() as db:
            return db.scalar(select(User).where(User.username == "china"))

    with TestingSession() as db:
        teacher_id = db.scalar(select(User.id).where(User.username == "teacher1"))
        boss_id = db.scalar(select(User.id).where(User.username == "china"))

    app.dependency_overrides[current_user] = as_student
    opened = client.post("/api/chat/conversations", json={"peer_user_id": teacher_id})
    conv_id = opened.json()["id"]
    client.post(f"/api/chat/conversations/{conv_id}/messages", json={"body": "旧消息"})

    pinned = client.patch(
        f"/api/chat/conversations/{conv_id}/prefs", json={"pinned": True, "muted": True}
    )
    assert pinned.status_code == 200, pinned.text
    assert pinned.json()["pinned"] is True
    assert pinned.json()["muted"] is True

    cleared = client.delete(f"/api/chat/conversations/{conv_id}?mode=clear_messages")
    assert cleared.status_code == 204

    # Student hid it; teacher still has the conversation but messages are gone.
    app.dependency_overrides[current_user] = as_teacher
    peer_list = client.get("/api/chat/conversations")
    assert any(row["id"] == conv_id for row in peer_list.json())
    peer_msgs = client.get(f"/api/chat/conversations/{conv_id}/messages")
    assert peer_msgs.status_code == 200
    assert peer_msgs.json() == []

    # Group chat.
    app.dependency_overrides[current_user] = as_student
    group = client.post(
        "/api/chat/conversations/group",
        json={"subject": "复习群", "member_user_ids": [teacher_id, boss_id]},
    )
    assert group.status_code == 201, group.text
    assert group.json()["kind"] == "GROUP"
    assert group.json()["title"] == "复习群"
    assert len(group.json()["participants"]) == 3

    app.dependency_overrides[current_user] = as_china
    boss_list = client.get("/api/chat/conversations")
    assert any(row["id"] == group.json()["id"] for row in boss_list.json())

    # @所有人 notifies muted members.
    group_id = group.json()["id"]
    app.dependency_overrides[current_user] = as_teacher
    assert (
        client.patch(
            f"/api/chat/conversations/{group_id}/prefs", json={"muted": True}
        ).status_code
        == 200
    )
    app.dependency_overrides[current_user] = as_student
    mention = client.post(
        f"/api/chat/conversations/{group_id}/messages",
        json={"body": "@所有人 明天考试"},
    )
    assert mention.status_code == 201
    assert mention.json()["mention_all"] is True

    app.dependency_overrides[current_user] = as_teacher
    muted_list = client.get("/api/chat/conversations")
    row = next(item for item in muted_list.json() if item["id"] == group_id)
    assert row["muted"] is True
    assert row["unread_count"] >= 1

    engine.dispose()

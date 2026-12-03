"""Feedback tickets: any user submits; only supervisory admins review/reply."""

from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import chat_models, feedback_models  # noqa: F401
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
    app.include_router(feedback_router, prefix="/api")

    def override_db():
        with TestingSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    return app, TestingSession, engine


def test_student_submit_and_supervisory_reply():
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
    created = client.post(
        "/api/feedback",
        json={"title": "无法交卷", "content": "点击交卷后一直转圈"},
    )
    assert created.status_code == 201, created.text
    ticket_id = created.json()["id"]
    assert created.json()["status"] == "OPEN"
    assert created.json()["submitter_username"] == "stu1"
    assert created.json()["conversation_id"] is not None

    mine = client.get("/api/feedback/mine")
    assert mine.status_code == 200
    assert len(mine.json()) == 1

    # Teacher may submit feedback but cannot list admin review queue.
    app.dependency_overrides[current_user] = as_teacher
    app.dependency_overrides[require_admin] = as_teacher
    forbidden = client.get("/api/admin/feedback")
    assert forbidden.status_code == 403
    teacher_ticket = client.post(
        "/api/feedback",
        json={"title": "阅卷导出失败", "content": "导出按钮无响应"},
    )
    assert teacher_ticket.status_code == 201, teacher_ticket.text

    app.dependency_overrides[current_user] = as_china
    app.dependency_overrides[require_admin] = as_china
    listed = client.get("/api/admin/feedback", params={"status": "OPEN"})
    assert listed.status_code == 200
    assert len(listed.json()) >= 1
    assert any(row["submitter_username"] == "stu1" for row in listed.json())

    fixing = client.patch(f"/api/admin/feedback/{ticket_id}/status", json={"status": "FIXING"})
    assert fixing.status_code == 200
    assert fixing.json()["status"] == "FIXING"

    replied = client.post(
        f"/api/admin/feedback/{ticket_id}/reply",
        json={"reply": "已修复交卷超时问题", "status": "DONE"},
    )
    assert replied.status_code == 200, replied.text
    assert replied.json()["status"] == "DONE"
    assert replied.json()["reply"] == "已修复交卷超时问题"
    assert replied.json()["replied_by_username"] == "china"

    thread = client.get(f"/api/feedback/{ticket_id}/messages")
    assert thread.status_code == 200
    assert len(thread.json()) >= 2

    app.dependency_overrides[current_user] = as_student
    after = client.get("/api/feedback/mine")
    assert after.json()[0]["reply"] == "已修复交卷超时问题"
    assert after.json()[0]["status"] == "DONE"
    follow = client.post(
        f"/api/feedback/{ticket_id}/messages",
        json={"body": "已确认可以交卷，谢谢"},
    )
    assert follow.status_code == 201, follow.text

    engine.dispose()

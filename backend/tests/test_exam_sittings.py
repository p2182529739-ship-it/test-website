"""Same-paper sittings vs clone."""

from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.exam_models import Exam, ExamAssignee, ExamQuestion
from app.exam_publish_routes import router as publish_router
from app.exam_routes import router as exam_router
from app.models import User
from app.org_models import ClassMember, ClassRoom, Organization
from app.question_models import Question
from app.security import current_user, hash_password, require_admin


def _setup():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    now = datetime.now(timezone.utc)
    with TestingSession() as db:
        db.add(Organization(id=1, name="默认组织"))
        admin = User(
            username="admin",
            email="admin@example.com",
            password_hash=hash_password("password123"),
            role="admin",
            org_id=1,
        )
        db.add(admin)
        db.flush()
        room = ClassRoom(name="二班", org_id=1, created_by=admin.id)
        db.add(room)
        db.flush()
        q = Question(
            question_code="ST-1",
            type="TRUE_FALSE",
            title="t",
            content="c",
            difficulty="EASY",
            answer=True,
            created_by=admin.id,
        )
        db.add(q)
        db.flush()
        exam = Exam(
            title="同卷多场次",
            description=None,
            duration_minutes=60,
            status="DRAFT",
            creation_mode="ORIGINAL",
            org_id=1,
            starts_at=now - timedelta(minutes=5),
            ends_at=now + timedelta(hours=2),
            created_by=admin.id,
        )
        db.add(exam)
        db.flush()
        exam.root_exam_id = exam.id
        db.add(ExamQuestion(exam_id=exam.id, question_id=q.id, position=1, score=5))
        db.add(ExamAssignee(exam_id=exam.id, class_id=room.id, user_id=None))
        db.add(ClassMember(class_id=room.id, user_id=admin.id))  # unused; keeps schema happy
        ids = {"admin_id": admin.id, "exam_id": exam.id, "class_id": room.id, "q_id": q.id}
        db.commit()

    app = FastAPI()
    app.include_router(exam_router)
    app.include_router(publish_router)

    def override_db():
        with TestingSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    return app, TestingSession, engine, ids


def test_create_sitting_shares_root_and_questions():
    app, TestingSession, engine, ids = _setup()
    client = TestClient(app)

    def as_admin():
        with TestingSession() as db:
            return db.get(User, ids["admin_id"])

    app.dependency_overrides[current_user] = as_admin
    app.dependency_overrides[require_admin] = as_admin

    published = client.post(f"/exams/{ids['exam_id']}/publish")
    assert published.status_code == 200, published.text

    now = datetime.now(timezone.utc)
    resp = client.post(
        f"/admin/exams/{ids['exam_id']}/sittings",
        json={
            "starts_at": (now + timedelta(days=1)).isoformat(),
            "ends_at": (now + timedelta(days=2)).isoformat(),
            "class_ids": [ids["class_id"]],
        },
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["creation_mode"] == "SITTING"
    assert body["status"] == "DRAFT"
    assert body["title"] == "同卷多场次"
    assert body["root_exam_id"] == ids["exam_id"]
    assert body["source_exam_id"] == ids["exam_id"]
    assert body["sitting_label"]
    assert "-" in body["sitting_label"]

    with TestingSession() as db:
        rows = db.scalars(select(ExamQuestion).where(ExamQuestion.exam_id == body["id"])).all()
        assert len(rows) == 1
        assert rows[0].question_id == ids["q_id"]
        assignees = db.scalars(select(ExamAssignee).where(ExamAssignee.exam_id == body["id"])).all()
        assert len(assignees) == 1
        assert assignees[0].class_id == ids["class_id"]

    # Second sitting same day → sequence increments
    resp2 = client.post(
        f"/admin/exams/{ids['exam_id']}/sittings",
        json={
            "starts_at": (now + timedelta(days=1, hours=1)).isoformat(),
            "ends_at": (now + timedelta(days=2)).isoformat(),
        },
    )
    assert resp2.status_code == 201
    assert resp2.json()["sitting_label"] != body["sitting_label"]
    assert resp2.json()["sitting_label"].rsplit("-", 1)[0] == body["sitting_label"].rsplit("-", 1)[0]

    grouped = client.get("/exams", params={"group_by": "root"})
    assert grouped.status_code == 200
    assert grouped.json()["total"] == 1
    assert grouped.json()["items"][0]["sitting_count"] == 3

    expanded = client.get("/exams", params={"root_exam_id": ids["exam_id"]})
    assert expanded.status_code == 200
    assert expanded.json()["total"] == 3

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_clone_starts_new_paper_family():
    app, TestingSession, engine, ids = _setup()
    client = TestClient(app)

    def as_admin():
        with TestingSession() as db:
            return db.get(User, ids["admin_id"])

    app.dependency_overrides[current_user] = as_admin
    app.dependency_overrides[require_admin] = as_admin

    cloned = client.post(f"/admin/exams/{ids['exam_id']}/clone")
    assert cloned.status_code == 201
    body = cloned.json()
    assert body["creation_mode"] == "CLONE"
    assert body["title"].endswith("（副本）")
    assert body["root_exam_id"] == body["id"]
    assert body["source_exam_id"] == ids["exam_id"]

    grouped = client.get("/exams", params={"group_by": "root"})
    assert grouped.status_code == 200
    assert grouped.json()["total"] == 2

    Base.metadata.drop_all(engine)
    engine.dispose()

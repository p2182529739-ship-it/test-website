"""Exam clone lineage and list filters (category / root / class)."""

from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.category_routes import router as category_router
from app.db import Base, get_db
from app.exam_models import Exam, ExamAssignee, ExamCategoryLink, ExamQuestion
from app.exam_routes import router as exam_router
from app.models import User
from app.org_models import ClassRoom, Organization
from app.question_models import ExamCategory, Question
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

        room = ClassRoom(name="一班", org_id=1, created_by=admin.id)
        db.add(room)
        db.flush()

        cat = ExamCategory(
            name="课程考核",
            full_path="课程考核",
            depth=0,
            sort_order=10,
            is_active=True,
        )
        db.add(cat)
        db.flush()

        q = Question(
            question_code="CL-1",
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
            title="原始试卷",
            description="desc",
            duration_minutes=90,
            status="PUBLISHED",
            org_id=1,
            starts_at=now - timedelta(hours=1),
            ends_at=now + timedelta(hours=2),
            scores_published=False,
            created_by=admin.id,
            root_exam_id=None,
        )
        db.add(exam)
        db.flush()
        exam.root_exam_id = exam.id
        db.add(ExamQuestion(exam_id=exam.id, question_id=q.id, position=1, score=5))
        db.add(ExamCategoryLink(exam_id=exam.id, category_id=cat.id))
        db.add(ExamAssignee(exam_id=exam.id, class_id=room.id, user_id=None))
        ids = {
            "admin_id": admin.id,
            "exam_id": exam.id,
            "category_id": cat.id,
            "class_id": room.id,
            "q_id": q.id,
        }
        db.commit()

    app = FastAPI()
    app.include_router(exam_router)
    app.include_router(category_router)

    def override_db():
        with TestingSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    return app, TestingSession, engine, ids


def test_clone_exam_copies_paper_and_lineage():
    app, TestingSession, engine, ids = _setup()
    client = TestClient(app)

    def as_admin():
        with TestingSession() as db:
            return db.get(User, ids["admin_id"])

    app.dependency_overrides[current_user] = as_admin
    app.dependency_overrides[require_admin] = as_admin

    resp = client.post(f"/admin/exams/{ids['exam_id']}/clone")
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "DRAFT"
    assert body["creation_mode"] == "CLONE"
    assert body["title"].endswith("（副本）")
    assert body["source_exam_id"] == ids["exam_id"]
    # Clone starts a new paper family (distinct from same-paper sittings).
    assert body["root_exam_id"] == body["id"]
    assert ids["category_id"] in body["category_ids"]
    assert body["starts_at"] is None
    assert body["ends_at"] is None
    assert body["scores_published"] is False

    with TestingSession() as db:
        rows = db.scalars(select(ExamQuestion).where(ExamQuestion.exam_id == body["id"])).all()
        assert len(rows) == 1
        assert rows[0].question_id == ids["q_id"]
        assert rows[0].score == 5

    listed = client.get("/exams", params={"root_exam_id": ids["exam_id"]})
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["id"] == ids["exam_id"]

    grouped = client.get("/exams", params={"group_by": "root"})
    assert grouped.status_code == 200
    assert grouped.json()["total"] == 2


def test_list_filters_by_category_and_class():
    app, TestingSession, engine, ids = _setup()
    client = TestClient(app)

    def as_admin():
        with TestingSession() as db:
            return db.get(User, ids["admin_id"])

    app.dependency_overrides[current_user] = as_admin
    app.dependency_overrides[require_admin] = as_admin

    by_cat = client.get("/exams", params={"category_id": ids["category_id"]})
    assert by_cat.status_code == 200
    assert by_cat.json()["total"] == 1
    assert by_cat.json()["items"][0]["id"] == ids["exam_id"]

    by_class = client.get("/exams", params={"class_id": ids["class_id"]})
    assert by_class.status_code == 200
    assert by_class.json()["total"] == 1
    assert by_class.json()["items"][0]["id"] == ids["exam_id"]
    assert "一班" in (by_class.json()["items"][0].get("class_names") or [])

    miss = client.get("/exams", params={"class_id": 99999})
    assert miss.status_code == 422

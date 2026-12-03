"""P3.2: favorites, notes, sets, daily, progress."""

from datetime import date

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.admin_practice_routes import router as admin_practice_router
from app.db import Base, get_db
from app.models import User
from app.org_models import Organization
from app.practice_plan_routes import router as practice_plan_router
from app.practice_routes import router as practice_router
from app.question_models import Question, QuestionTag, Tag  # noqa: F401
from app.security import current_user, hash_password


def _setup():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        org = Organization(id=1, name="默认组织")
        admin = User(
            username="admin",
            email="admin@example.com",
            password_hash=hash_password("password123"),
            role="admin",
            org_id=1,
        )
        student = User(
            username="student",
            email="student@example.com",
            password_hash=hash_password("password123"),
            role="student",
            org_id=1,
        )
        db.add_all([org, admin, student])
        db.flush()
        tag = Tag(name="基础", full_path="基础", depth=0, sort_order=1, is_active=True)
        db.add(tag)
        db.flush()
        q1 = Question(
            question_code="P32-1",
            type="SINGLE_CHOICE",
            title="题一",
            content="题干\nA. 对\nB. 错",
            difficulty="EASY",
            answer="A",
            explanation="A",
            created_by=admin.id,
        )
        q2 = Question(
            question_code="P32-2",
            type="SINGLE_CHOICE",
            title="题二",
            content="题干\nA. 对\nB. 错",
            difficulty="MEDIUM",
            answer="A",
            created_by=admin.id,
        )
        db.add_all([q1, q2])
        db.flush()
        db.add(QuestionTag(question_id=q1.id, tag_id=tag.id))
        db.add(QuestionTag(question_id=q2.id, tag_id=tag.id))
        ids = {
            "student_id": student.id,
            "admin_id": admin.id,
            "q1": q1.id,
            "q2": q2.id,
        }
        db.commit()

    app = FastAPI()
    app.include_router(practice_router, prefix="/api")
    app.include_router(practice_plan_router, prefix="/api")
    app.include_router(admin_practice_router, prefix="/api")

    def override_db():
        with TestingSession() as db:
            yield db

    state = {"role": "student"}

    def as_user():
        with TestingSession() as db:
            uid = ids["student_id"] if state["role"] == "student" else ids["admin_id"]
            return db.get(User, uid)

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = as_user
    return app, TestingSession, engine, ids, state


def test_favorites_notes_and_set_flow():
    app, TestingSession, engine, ids, state = _setup()
    client = TestClient(app)
    q1, q2 = ids["q1"], ids["q2"]

    assert client.post(f"/api/student/practice/favorites/{q1}").status_code == 204
    favs = client.get("/api/student/practice/favorites")
    assert favs.status_code == 200
    assert len(favs.json()) == 1

    note = client.put(
        f"/api/student/practice/notes/{q1}",
        json={"body": "记住选 A"},
    )
    assert note.status_code == 200
    assert note.json()["body"] == "记住选 A"

    created = client.post(
        "/api/student/practice/sets",
        json={"title": "我的题单", "question_ids": [q1, q2]},
    )
    assert created.status_code == 201, created.text
    set_id = created.json()["id"]
    assert created.json()["item_count"] == 2
    assert created.json()["visibility"] == "PRIVATE"

    start = client.post(f"/api/student/practice/sets/{set_id}/start")
    assert start.status_code == 200
    assert start.json()["next_question_id"] == q1
    assert start.json()["done"] is False

    wrong = client.post(
        f"/api/student/practice/questions/{q1}/submit",
        json={"answer": "B"},
    )
    assert wrong.status_code == 200
    ok = client.post(
        f"/api/student/practice/questions/{q1}/submit",
        json={"answer": "A"},
    )
    assert ok.status_code == 200
    assert ok.json()["is_correct"] is True

    start2 = client.post(f"/api/student/practice/sets/{set_id}/start")
    assert start2.json()["next_question_id"] == q2
    assert start2.json()["solved_count"] == 1

    detail = client.get(f"/api/student/practice/sets/{set_id}")
    assert detail.json()["solved_count"] == 1
    assert detail.json()["items"][0]["status"] in ("SOLVED", "MASTERED")

    progress = client.get("/api/student/practice/progress/summary")
    assert progress.status_code == 200
    assert progress.json()["solved_count"] >= 1
    assert progress.json()["favorite_count"] == 1
    assert len(progress.json()["heat"]) == 30

    engine.dispose()


def test_admin_org_set_and_daily():
    app, TestingSession, engine, ids, state = _setup()
    client = TestClient(app)
    q1 = ids["q1"]

    state["role"] = "admin"
    created = client.post(
        "/api/admin/practice/sets",
        json={
            "title": "课程题单",
            "visibility": "ORG",
            "question_ids": [q1],
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["visibility"] == "ORG"

    today = date.today().isoformat()
    daily = client.put(
        "/api/admin/practice/daily",
        json={"challenge_date": today, "question_id": q1},
    )
    assert daily.status_code == 200, daily.text
    assert daily.json()["question_id"] == q1

    state["role"] = "student"
    sets = client.get("/api/student/practice/sets")
    assert sets.status_code == 200
    assert any(s["title"] == "课程题单" for s in sets.json())

    student_daily = client.get("/api/student/practice/daily")
    assert student_daily.status_code == 200
    assert student_daily.json()["question_id"] == q1
    assert student_daily.json()["completed"] is False

    done = client.post("/api/student/practice/daily/complete")
    assert done.status_code == 200
    assert done.json()["completed"] is True

    engine.dispose()

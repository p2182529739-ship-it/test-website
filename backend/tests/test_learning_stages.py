"""Learning stages CRUD and question filtering."""

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.models import User
from app.org_models import Organization
from app.question_models import LearningStage, Question, QuestionStage
from app.question_routes import router as question_router
from app.security import current_user, hash_password, require_admin
from app.stage_routes import router as stage_router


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
        db.add_all([admin, student])
        db.flush()
        root = LearningStage(
            name="基础阶段", full_path="基础阶段", depth=0, sort_order=10, is_active=True
        )
        db.add(root)
        db.flush()
        child = LearningStage(
            name="C语言基础",
            parent_id=root.id,
            full_path="基础阶段 / C语言基础",
            depth=1,
            sort_order=11,
            is_active=True,
        )
        db.add(child)
        db.flush()
        q = Question(
            question_code="LS-1",
            type="TRUE_FALSE",
            title="t",
            content="c",
            difficulty="EASY",
            answer=True,
            created_by=admin.id,
        )
        db.add(q)
        db.flush()
        db.add(QuestionStage(question_id=q.id, stage_id=child.id))
        ids = {
            "admin_id": admin.id,
            "student_id": student.id,
            "root_id": root.id,
            "child_id": child.id,
            "q_id": q.id,
        }
        db.commit()

    app = FastAPI()
    app.include_router(stage_router)
    app.include_router(question_router)

    def override_db():
        with TestingSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    return app, TestingSession, engine, ids


def test_list_and_filter_by_stage():
    app, TestingSession, engine, ids = _setup()
    client = TestClient(app)

    def as_admin():
        with TestingSession() as db:
            return db.get(User, ids["admin_id"])

    def as_student():
        with TestingSession() as db:
            return db.get(User, ids["student_id"])

    app.dependency_overrides[current_user] = as_admin
    app.dependency_overrides[require_admin] = as_admin

    stages = client.get("/learning-stages")
    assert stages.status_code == 200
    assert len(stages.json()) >= 2

    filtered = client.get("/questions", params={"stage_id": ids["root_id"]})
    assert filtered.status_code == 200
    assert filtered.json()["total"] >= 1
    item = next(row for row in filtered.json()["items"] if row["id"] == ids["q_id"])
    assert any(s["id"] == ids["child_id"] for s in item["stages"])

    app.dependency_overrides[current_user] = as_student
    # Restore real require_admin so role checks run against the student override.
    app.dependency_overrides.pop(require_admin, None)
    assert client.get("/learning-stages").status_code == 200
    assert (
        client.post(
            "/learning-stages",
            json={"name": "黑客阶段", "parent_id": None, "sort_order": 99, "is_active": True},
        ).status_code
        == 403
    )

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_create_question_with_stage_ids():
    app, TestingSession, engine, ids = _setup()
    client = TestClient(app)

    def as_admin():
        with TestingSession() as db:
            return db.get(User, ids["admin_id"])

    app.dependency_overrides[current_user] = as_admin
    app.dependency_overrides[require_admin] = as_admin

    created = client.post(
        "/questions",
        json={
            "question_code": "LS-2",
            "type": "TRUE_FALSE",
            "title": "stage q",
            "content": "content",
            "difficulty": "EASY",
            "answer": False,
            "explanation": None,
            "tag_ids": [],
            "stage_ids": [ids["root_id"]],
            "programming": None,
        },
    )
    assert created.status_code == 201
    body = created.json()
    assert [s["id"] for s in body["stages"]] == [ids["root_id"]]

    with TestingSession() as db:
        links = db.scalars(select(QuestionStage).where(QuestionStage.question_id == body["id"])).all()
        assert len(links) == 1

    Base.metadata.drop_all(engine)
    engine.dispose()

"""Hierarchical tag API: sibling uniqueness, cycles, delete guards, path sync."""
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.models import User
from app.question_models import Question, QuestionTag, Tag
from app.question_routes import router
from app.security import current_user, require_admin


def _client():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        admin = User(username="admin", email="admin@example.com", password_hash="x", role="admin")
        db.add(admin)
        db.commit()
        db.refresh(admin)
        admin_id = admin.id

    app = FastAPI()
    app.include_router(router)

    def override_db():
        with TestingSession() as db:
            yield db

    def override_admin():
        with TestingSession() as db:
            return db.get(User, admin_id)

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = override_admin
    app.dependency_overrides[require_admin] = require_admin
    return TestClient(app), TestingSession, engine, admin_id


def test_create_move_and_sibling_uniqueness():
    client, TestingSession, engine, admin_id = _client()
    root = client.post("/tags", json={"name": "C语言", "category": "knowledge"}).json()
    child = client.post(
        "/tags", json={"name": "指针", "category": "knowledge", "parent_id": root["id"]}
    ).json()
    assert child["full_path"] == "C语言 / 指针"
    assert child["depth"] == 1

    # Same leaf name under a different parent is allowed after sibling-unique migration semantics.
    other = client.post("/tags", json={"name": "Linux", "category": "knowledge"}).json()
    twin = client.post(
        "/tags", json={"name": "指针", "category": "knowledge", "parent_id": other["id"]}
    )
    assert twin.status_code == 201
    assert twin.json()["full_path"] == "Linux / 指针"

    duplicate = client.post(
        "/tags", json={"name": "指针", "category": "knowledge", "parent_id": root["id"]}
    )
    assert duplicate.status_code == 409

    moved = client.put(
        f"/tags/{child['id']}",
        json={"name": "指针基础", "category": "knowledge", "parent_id": other["id"]},
    )
    assert moved.status_code == 200
    assert moved.json()["full_path"] == "Linux / 指针基础"

    cycle = client.put(
        f"/tags/{other['id']}",
        json={"name": "Linux", "category": "knowledge", "parent_id": twin.json()["id"]},
    )
    assert cycle.status_code == 422
    assert "cycle" in cycle.json()["detail"].lower()

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_delete_blocked_when_questions_or_children_exist():
    client, TestingSession, engine, admin_id = _client()
    root = client.post("/tags", json={"name": "Root", "category": None}).json()
    child = client.post(
        "/tags", json={"name": "Child", "category": None, "parent_id": root["id"]}
    ).json()
    blocked = client.delete(f"/tags/{root['id']}")
    assert blocked.status_code == 409
    assert "child tag" in blocked.json()["detail"].lower()

    with TestingSession() as db:
        question = Question(
            question_code="T-1",
            type="TRUE_FALSE",
            title="t",
            content="c",
            difficulty="EASY",
            answer=True,
            created_by=admin_id,
        )
        db.add(question)
        db.flush()
        db.add(QuestionTag(question_id=question.id, tag_id=child["id"]))
        db.commit()

    blocked_child = client.delete(f"/tags/{child['id']}")
    assert blocked_child.status_code == 409
    assert "1 question" in blocked_child.json()["detail"].lower()

    with TestingSession() as db:
        link = db.scalar(select(QuestionTag).where(QuestionTag.tag_id == child["id"]))
        db.delete(link)
        db.commit()

    assert client.delete(f"/tags/{child['id']}").status_code == 204
    assert client.delete(f"/tags/{root['id']}").status_code == 204
    Base.metadata.drop_all(engine)
    engine.dispose()

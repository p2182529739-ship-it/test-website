"""Exam runtime_status and scores_published visibility."""

from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.attempt_models import AttemptAnswer, ExamAttempt
from app.attempt_routes import router as attempt_router
from app.db import Base, get_db
from app.exam_models import Exam, ExamQuestion
from app.exam_routes import router as exam_router
from app.models import User
from app.org_models import Organization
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
        student = User(
            username="student",
            email="student@example.com",
            password_hash=hash_password("password123"),
            role="student",
            org_id=1,
        )
        db.add_all([admin, student])
        db.flush()
        q = Question(
            question_code="LC-1",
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
            title="生命周期考试",
            description=None,
            duration_minutes=60,
            status="PUBLISHED",
            org_id=1,
            starts_at=now - timedelta(hours=1),
            ends_at=now + timedelta(hours=2),
            scores_published=False,
            created_by=admin.id,
        )
        db.add(exam)
        db.flush()
        link = ExamQuestion(exam_id=exam.id, question_id=q.id, position=1, score=5)
        db.add(link)
        db.flush()
        attempt = ExamAttempt(
            exam_id=exam.id,
            user_id=student.id,
            status="SUBMITTED",
            started_at=now - timedelta(minutes=30),
            submitted_at=now - timedelta(minutes=5),
            total_score=5,
            max_score=5,
        )
        db.add(attempt)
        db.flush()
        db.add(
            AttemptAnswer(
                attempt_id=attempt.id,
                exam_question_id=link.id,
                answer=True,
                earned_score=5,
                is_correct=True,
            )
        )
        ids = {
            "admin_id": admin.id,
            "student_id": student.id,
            "exam_id": exam.id,
            "attempt_id": attempt.id,
        }
        db.commit()

    app = FastAPI()
    app.include_router(exam_router)
    app.include_router(attempt_router)

    def override_db():
        with TestingSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    return app, TestingSession, engine, ids


def test_runtime_status_and_score_gate():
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
    listed = client.get("/exams", params={"runtime_status": "ONGOING"})
    assert listed.status_code == 200
    item = next(row for row in listed.json()["items"] if row["id"] == ids["exam_id"])
    assert item["runtime_status"] == "ONGOING"
    assert item["scores_published"] is False

    app.dependency_overrides[current_user] = as_student
    app.dependency_overrides.pop(require_admin, None)
    pending = client.get(f"/attempts/{ids['attempt_id']}/result")
    assert pending.status_code == 200
    body = pending.json()
    assert body["scores_pending"] is True
    assert body["total_score"] is None
    assert body["answers"] == []

    app.dependency_overrides[current_user] = as_admin
    app.dependency_overrides[require_admin] = as_admin
    released = client.post(f"/exams/{ids['exam_id']}/publish-scores")
    assert released.status_code == 200
    assert released.json()["scores_published"] is True

    app.dependency_overrides[current_user] = as_student
    app.dependency_overrides.pop(require_admin, None)
    visible = client.get(f"/attempts/{ids['attempt_id']}/result")
    assert visible.status_code == 200
    assert visible.json()["scores_pending"] is False
    assert visible.json()["total_score"] == 5

    Base.metadata.drop_all(engine)
    engine.dispose()

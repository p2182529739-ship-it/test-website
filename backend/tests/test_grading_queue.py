"""Org-wide grading queue: pending manual answers and publish-ready exams."""

from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.attempt_models import AttemptAnswer, ExamAttempt
from app.db import Base, get_db
from app.exam_models import Exam, ExamQuestion, ExamQuestionSnapshot
from app.grading_routes import router as grading_router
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
        db.flush()
        admin = User(
            username="admin",
            email="admin@example.com",
            password_hash=hash_password("password123"),
            role="admin",
            org_id=1,
        )
        student = User(
            username="S001",
            email="s001@students.example.com",
            password_hash=hash_password("password123"),
            role="student",
            org_id=1,
        )
        db.add_all([admin, student])
        db.flush()
        q_sa = Question(
            question_code="GQ-SA-1",
            type="SHORT_ANSWER",
            title="主观题",
            content="简述队列",
            difficulty="MEDIUM",
            answer="FIFO",
            created_by=admin.id,
        )
        db.add(q_sa)
        db.flush()
        exam = Exam(
            title="待阅队列考试",
            description=None,
            duration_minutes=60,
            status="PUBLISHED",
            org_id=1,
            starts_at=now - timedelta(hours=2),
            ends_at=now - timedelta(minutes=5),
            scores_published=False,
            created_by=admin.id,
        )
        db.add(exam)
        db.flush()
        link = ExamQuestion(exam_id=exam.id, question_id=q_sa.id, position=1, score=10)
        db.add(link)
        db.flush()
        db.add(
            ExamQuestionSnapshot(
                exam_question_id=link.id,
                question_code=q_sa.question_code,
                type=q_sa.type,
                title=q_sa.title,
                content=q_sa.content,
                difficulty=q_sa.difficulty,
                answer=q_sa.answer,
                explanation=None,
                programming=None,
                qa_rubrics=None,
            )
        )
        attempt = ExamAttempt(
            exam_id=exam.id,
            user_id=student.id,
            status="SUBMITTED",
            started_at=now - timedelta(hours=1),
            submitted_at=now - timedelta(minutes=10),
            total_score=None,
            max_score=10,
        )
        db.add(attempt)
        db.flush()
        db.add(
            AttemptAnswer(
                attempt_id=attempt.id,
                exam_question_id=link.id,
                answer="先进先出",
                earned_score=None,
            )
        )
        db.commit()
        ids = {"exam_id": exam.id, "attempt_id": attempt.id, "link_id": link.id}

    app = FastAPI()
    app.include_router(grading_router, prefix="/api")

    def _override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    def _override_user():
        db = TestingSession()
        try:
            return db.scalar(select(User).where(User.username == "admin"))
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[current_user] = _override_user
    app.dependency_overrides[require_admin] = _override_user
    return app, TestingSession, ids


def test_grading_queue_lists_pending_exam():
    app, _Session, ids = _setup()
    client = TestClient(app)
    res = client.get("/api/admin/grading/queue")
    assert res.status_code == 200
    body = res.json()
    assert body["total"] >= 1
    row = next(item for item in body["items"] if item["exam_id"] == ids["exam_id"])
    assert row["pending_answer_count"] == 1
    assert row["pending_attempt_count"] == 1
    assert row["can_publish"] is False
    assert row["scores_published"] is False


def test_grading_queue_can_publish_when_scored():
    app, Session, ids = _setup()
    with Session() as db:
        answer = db.scalar(
            select(AttemptAnswer).where(AttemptAnswer.attempt_id == ids["attempt_id"])
        )
        assert answer is not None
        answer.earned_score = 8
        db.commit()

    client = TestClient(app)
    res = client.get("/api/admin/grading/queue")
    assert res.status_code == 200
    body = res.json()
    row = next(item for item in body["items"] if item["exam_id"] == ids["exam_id"])
    assert row["pending_answer_count"] == 0
    assert row["can_publish"] is True

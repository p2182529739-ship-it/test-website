"""Exam programming mid-attempt run/submit + Judge0 rate limit."""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.attempt_models import AttemptAnswer, ExamAttempt
from app.attempt_routes import router as attempt_router
from app.db import Base, get_db
from app.exam_models import Exam, ExamQuestion, ExamQuestionSnapshot
from app.judge0_limiter import reset_limiter_for_tests
from app.models import User
from app.org_models import Organization
from app.question_models import Question
from app.security import current_user, hash_password, require_admin


def _programming_snapshot():
    return {
        "allowed_languages": ["python"],
        "time_limit_ms": 2000,
        "memory_limit_kb": 131072,
        "test_cases": [
            {
                "input_data": "1 2",
                "expected_output": "3",
                "is_public": True,
                "score": 1,
            },
            {
                "input_data": "4 5",
                "expected_output": "9",
                "is_public": False,
                "score": 1,
            },
        ],
    }


def _setup():
    reset_limiter_for_tests()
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
        q = Question(
            question_code="PG-1",
            type="PROGRAMMING",
            title="Sum",
            content="sum",
            difficulty="EASY",
            answer=None,
            created_by=admin.id,
        )
        db.add(q)
        db.flush()
        exam = Exam(
            title="编程考试",
            description=None,
            duration_minutes=60,
            status="PUBLISHED",
            org_id=1,
            starts_at=now - timedelta(hours=1),
            ends_at=now + timedelta(hours=1),
            scores_published=False,
            created_by=admin.id,
        )
        db.add(exam)
        db.flush()
        link = ExamQuestion(exam_id=exam.id, question_id=q.id, position=1, score=10)
        db.add(link)
        db.flush()
        db.add(
            ExamQuestionSnapshot(
                exam_question_id=link.id,
                question_code=q.question_code,
                type=q.type,
                title=q.title,
                content=q.content,
                difficulty=q.difficulty,
                answer=None,
                explanation=None,
                programming=_programming_snapshot(),
                qa_rubrics=None,
            )
        )
        attempt = ExamAttempt(
            exam_id=exam.id,
            user_id=student.id,
            status="IN_PROGRESS",
            started_at=now - timedelta(minutes=5),
            submitted_at=None,
            total_score=None,
            max_score=10,
            focus_leave_count=0,
        )
        db.add(attempt)
        db.commit()
        ids = {
            "attempt_id": attempt.id,
            "exam_question_id": link.id,
            "student_id": student.id,
        }

    app = FastAPI()
    app.include_router(attempt_router, prefix="/api")

    def _override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    def _override_user():
        db = TestingSession()
        try:
            return db.scalar(select(User).where(User.username == "S001"))
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[current_user] = _override_user
    app.dependency_overrides[require_admin] = _override_user
    return app, TestingSession, ids


def test_run_public_only_does_not_score():
    app, Session, ids = _setup()
    client = TestClient(app)
    answer = {"language": "python", "code": "print(3)"}

    with patch(
        "app.programming_judge.judge_exam_programming_public_only",
        return_value=(
            True,
            {
                "engine": "judge0",
                "status": "DONE",
                "message": None,
                "language": "python",
                "passed": 1,
                "total": 1,
                "cases": [
                    {
                        "index": 1,
                        "is_public": True,
                        "passed": True,
                        "status": "Accepted",
                        "stdout_preview": "3",
                    }
                ],
            },
        ),
    ):
        res = client.post(
            f"/api/attempts/{ids['attempt_id']}/questions/{ids['exam_question_id']}/run",
            json={"exam_question_id": ids["exam_question_id"], "answer": answer},
        )
    assert res.status_code == 200
    body = res.json()
    assert body["kind"] == "RUN"
    assert body["earned_score"] is None
    assert body["judge_detail"]["total"] == 1
    cases = body["judge_detail"]["cases"]
    assert all(c.get("is_public") for c in cases)
    with Session() as db:
        item = db.scalar(
            select(AttemptAnswer).where(
                AttemptAnswer.attempt_id == ids["attempt_id"],
                AttemptAnswer.exam_question_id == ids["exam_question_id"],
            )
        )
        assert item is not None
        assert item.earned_score is None


def test_submit_updates_score():
    app, Session, ids = _setup()
    client = TestClient(app)
    answer = {"language": "python", "code": "print(int(input())+int(input()))"}

    with patch(
        "app.programming_judge.judge_exam_programming",
        return_value=(
            10,
            True,
            {
                "engine": "judge0",
                "status": "DONE",
                "message": None,
                "language": "python",
                "passed": 2,
                "total": 2,
                "cases": [
                    {"index": 1, "is_public": True, "passed": True, "status": "Accepted"},
                    {"index": 2, "is_public": False, "passed": True, "status": "Accepted"},
                ],
            },
        ),
    ):
        res = client.post(
            f"/api/attempts/{ids['attempt_id']}/questions/{ids['exam_question_id']}/submit",
            json={"exam_question_id": ids["exam_question_id"], "answer": answer},
        )
    assert res.status_code == 200
    body = res.json()
    assert body["kind"] == "SUBMIT"
    assert body["earned_score"] == 10
    assert body["is_correct"] is True
    with Session() as db:
        item = db.scalar(
            select(AttemptAnswer).where(
                AttemptAnswer.attempt_id == ids["attempt_id"],
                AttemptAnswer.exam_question_id == ids["exam_question_id"],
            )
        )
        assert item is not None
        assert item.earned_score == 10
        assert item.judge_detail is not None


def test_judge_error_message_surfaced():
    app, _Session, ids = _setup()
    client = TestClient(app)
    with patch(
        "app.programming_judge.judge_exam_programming_public_only",
        return_value=(
            None,
            {
                "engine": "judge0",
                "status": "ERROR",
                "message": "评测队列繁忙，请稍后重试",
                "language": "python",
                "passed": 0,
                "total": 1,
                "cases": [],
            },
        ),
    ):
        res = client.post(
            f"/api/attempts/{ids['attempt_id']}/questions/{ids['exam_question_id']}/run",
            json={
                "exam_question_id": ids["exam_question_id"],
                "answer": {"language": "python", "code": "print(1)"},
            },
        )
    assert res.status_code == 200
    assert res.json()["judge_detail"]["message"] == "评测队列繁忙，请稍后重试"


def test_user_rate_limit_429():
    from app.config import settings

    app, _Session, ids = _setup()
    client = TestClient(app)
    original = settings.judge0_user_rate_per_minute
    settings.judge0_user_rate_per_minute = 1
    try:
        with patch(
            "app.programming_judge.judge_exam_programming_public_only",
            return_value=(
                True,
                {
                    "engine": "judge0",
                    "status": "DONE",
                    "message": None,
                    "language": "python",
                    "passed": 1,
                    "total": 1,
                    "cases": [],
                },
            ),
        ):
            first = client.post(
                f"/api/attempts/{ids['attempt_id']}/questions/{ids['exam_question_id']}/run",
                json={
                    "exam_question_id": ids["exam_question_id"],
                    "answer": {"language": "python", "code": "print(1)"},
                },
            )
            second = client.post(
                f"/api/attempts/{ids['attempt_id']}/questions/{ids['exam_question_id']}/run",
                json={
                    "exam_question_id": ids["exam_question_id"],
                    "answer": {"language": "python", "code": "print(1)"},
                },
            )
        assert first.status_code == 200
        assert second.status_code == 429
    finally:
        settings.judge0_user_rate_per_minute = original
        reset_limiter_for_tests()

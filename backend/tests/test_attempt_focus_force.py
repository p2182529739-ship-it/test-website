"""Focus-leave soft anti-cheat + admin force-submit."""

from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.attempt_models import AttemptAnswer, ExamAttempt
from app.attempt_routes import router as attempt_router
from app.db import Base, get_db
from app.exam_models import Exam, ExamQuestion, ExamQuestionSnapshot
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
        q = Question(
            question_code="FOC-TF-1",
            type="TRUE_FALSE",
            title="对错",
            content="1=1?",
            difficulty="EASY",
            answer=True,
            created_by=admin.id,
        )
        db.add(q)
        db.flush()
        exam = Exam(
            title="切屏考试",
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
        link = ExamQuestion(exam_id=exam.id, question_id=q.id, position=1, score=5)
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
                answer=q.answer,
                explanation=None,
                programming=None,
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
            max_score=5,
            focus_leave_count=0,
        )
        db.add(attempt)
        db.flush()
        db.add(
            AttemptAnswer(
                attempt_id=attempt.id,
                exam_question_id=link.id,
                answer=True,
            )
        )
        db.commit()
        ids = {
            "attempt_id": attempt.id,
            "admin_id": admin.id,
            "student_id": student.id,
        }

    app = FastAPI()
    app.include_router(attempt_router, prefix="/api")
    state = {"actor": "student"}

    def _override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    def _override_user():
        db = TestingSession()
        try:
            username = "admin" if state["actor"] == "admin" else "S001"
            return db.scalar(select(User).where(User.username == username))
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[current_user] = _override_user
    app.dependency_overrides[require_admin] = _override_user
    return app, TestingSession, ids, state


def test_focus_leave_increments():
    app, Session, ids, state = _setup()
    state["actor"] = "student"
    client = TestClient(app)
    res = client.post(f"/api/attempts/{ids['attempt_id']}/focus-leave")
    assert res.status_code == 200
    assert res.json()["focus_leave_count"] == 1
    with Session() as db:
        attempt = db.get(ExamAttempt, ids["attempt_id"])
        assert attempt is not None
        assert attempt.focus_leave_count == 1
        assert attempt.status == "IN_PROGRESS"


def test_admin_force_submit():
    app, Session, ids, state = _setup()
    state["actor"] = "admin"
    client = TestClient(app)
    res = client.post(f"/api/admin/attempts/{ids['attempt_id']}/force-submit")
    assert res.status_code == 200
    with Session() as db:
        attempt = db.get(ExamAttempt, ids["attempt_id"])
        assert attempt is not None
        assert attempt.status == "TIMED_OUT"
        assert attempt.submitted_at is not None


def test_focus_leave_limit_force_submits():
    app, Session, ids, state = _setup()
    state["actor"] = "student"
    client = TestClient(app)
    with Session() as db:
        attempt = db.get(ExamAttempt, ids["attempt_id"])
        assert attempt is not None
        exam = db.get(Exam, attempt.exam_id)
        assert exam is not None
        exam.focus_leave_limit = 1
        db.commit()

    res = client.post(f"/api/attempts/{ids['attempt_id']}/focus-leave")
    assert res.status_code == 200
    body = res.json()
    assert body["forced"] is True
    assert body["focus_leave_count"] == 1
    with Session() as db:
        attempt = db.get(ExamAttempt, ids["attempt_id"])
        assert attempt is not None
        assert attempt.status == "TIMED_OUT"
        from app.exam_models import ExamBehaviorEvent

        events = db.scalars(
            select(ExamBehaviorEvent).where(ExamBehaviorEvent.attempt_id == attempt.id)
        ).all()
        types = {e.event_type for e in events}
        assert "FOCUS_LEAVE" in types
        assert "FORCE_SUBMIT" in types


def test_exam_broadcast_poll():
    app, Session, ids, state = _setup()
    state["actor"] = "admin"
    client = TestClient(app)
    with Session() as db:
        attempt = db.get(ExamAttempt, ids["attempt_id"])
        exam_id = attempt.exam_id

    create = client.post(
        f"/api/admin/exams/{exam_id}/broadcasts",
        json={"body": "请注意第1题勘误"},
    )
    assert create.status_code == 200
    broadcast_id = create.json()["id"]

    state["actor"] = "student"
    poll = client.get(f"/api/attempts/{ids['attempt_id']}/broadcasts?after_id=0")
    assert poll.status_code == 200
    items = poll.json()["items"]
    assert len(items) == 1
    assert items[0]["id"] == broadcast_id
    assert "勘误" in items[0]["body"]

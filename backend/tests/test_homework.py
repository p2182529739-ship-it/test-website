"""Independent homework entity: assign, deadline, submission limits, run vs submit."""

from datetime import datetime, timedelta, timezone
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.homework_models import Homework, HomeworkAssignee, HomeworkQuestion, HomeworkSubmission
from app.homework_routes import router as homework_router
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
        outsider = User(
            username="S002",
            email="s002@students.example.com",
            password_hash=hash_password("password123"),
            role="student",
            org_id=1,
        )
        db.add_all([admin, student, outsider])
        db.flush()
        classroom = ClassRoom(org_id=1, name="一班", created_by=admin.id)
        other_class = ClassRoom(org_id=1, name="二班", created_by=admin.id)
        db.add_all([classroom, other_class])
        db.flush()
        db.add(ClassMember(class_id=classroom.id, user_id=student.id))
        db.add(ClassMember(class_id=other_class.id, user_id=outsider.id))
        q = Question(
            question_code="HW-TF-1",
            type="TRUE_FALSE",
            title="对错",
            content="1=1?",
            difficulty="EASY",
            answer=True,
            created_by=admin.id,
        )
        prog = Question(
            question_code="HW-PG-1",
            type="PROGRAMMING",
            title="Sum",
            content="sum",
            difficulty="EASY",
            answer=None,
            created_by=admin.id,
        )
        db.add_all([q, prog])
        db.flush()
        hw = Homework(
            org_id=1,
            title="作业1",
            description=None,
            starts_at=now - timedelta(hours=1),
            due_at=now + timedelta(days=1),
            allow_late=False,
            max_submissions=1,
            status="DRAFT",
            created_by=admin.id,
        )
        db.add(hw)
        db.flush()
        link = HomeworkQuestion(
            homework_id=hw.id,
            question_id=q.id,
            position=1,
            score=5,
            question_snapshot=None,
        )
        prog_link = HomeworkQuestion(
            homework_id=hw.id,
            question_id=prog.id,
            position=2,
            score=10,
            question_snapshot=None,
        )
        db.add_all([link, prog_link])
        db.add(HomeworkAssignee(homework_id=hw.id, class_id=classroom.id))
        db.commit()
        ids = {
            "homework_id": hw.id,
            "tf_link_id": link.id,
            "prog_link_id": prog_link.id,
            "class_id": classroom.id,
            "tf_qid": q.id,
            "prog_qid": prog.id,
            "admin_id": admin.id,
            "student_id": student.id,
            "outsider_id": outsider.id,
        }

    app = FastAPI()
    app.include_router(homework_router, prefix="/api")
    state = {"actor": "admin"}

    def _override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    def _override_user():
        db = TestingSession()
        try:
            username = {"admin": "admin", "student": "S001", "outsider": "S002"}[state["actor"]]
            return db.scalar(select(User).where(User.username == username))
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    app.dependency_overrides[current_user] = _override_user
    app.dependency_overrides[require_admin] = _override_user
    return app, TestingSession, ids, state


def _publish(client, Session, ids):
    # Snapshot via publish endpoint
    res = client.post(f"/api/admin/homeworks/{ids['homework_id']}/publish")
    assert res.status_code == 200
    assert res.json()["status"] == "PUBLISHED"


def test_unassigned_class_cannot_see():
    app, Session, ids, state = _setup()
    client = TestClient(app)
    state["actor"] = "admin"
    _publish(client, Session, ids)

    state["actor"] = "outsider"
    res = client.get("/api/student/homeworks")
    assert res.status_code == 200
    assert res.json() == []

    denied = client.get(f"/api/student/homeworks/{ids['homework_id']}")
    assert denied.status_code == 403


def test_deadline_blocks_submit():
    app, Session, ids, state = _setup()
    client = TestClient(app)
    state["actor"] = "admin"
    _publish(client, Session, ids)
    with Session() as db:
        hw = db.get(Homework, ids["homework_id"])
        hw.due_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        hw.allow_late = False
        db.commit()

    state["actor"] = "student"
    res = client.post(
        f"/api/student/homeworks/{ids['homework_id']}/questions/{ids['tf_link_id']}/submit",
        json={"answer": True},
    )
    assert res.status_code == 422


def test_max_submissions_and_run_not_counted():
    app, Session, ids, state = _setup()
    client = TestClient(app)
    state["actor"] = "admin"
    _publish(client, Session, ids)

    # Ensure programming snapshot exists after publish
    with Session() as db:
        link = db.get(HomeworkQuestion, ids["prog_link_id"])
        assert link is not None
        if not link.question_snapshot:
            link.question_snapshot = {
                "question_code": "HW-PG-1",
                "type": "PROGRAMMING",
                "title": "Sum",
                "content": "sum",
                "difficulty": "EASY",
                "answer": None,
                "programming": {
                    "allowed_languages": ["python"],
                    "time_limit_ms": 2000,
                    "memory_limit_kb": 131072,
                    "test_cases": [
                        {
                            "input_data": "1 2",
                            "expected_output": "3",
                            "is_public": True,
                            "score": 1,
                        }
                    ],
                },
            }
            db.commit()

    state["actor"] = "student"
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
        run = client.post(
            f"/api/student/homeworks/{ids['homework_id']}/questions/{ids['prog_link_id']}/run",
            json={"answer": {"language": "python", "code": "print(3)"}},
        )
    assert run.status_code == 200
    assert run.json()["kind"] == "RUN"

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
                "passed": 1,
                "total": 1,
                "cases": [],
            },
        ),
    ):
        first = client.post(
            f"/api/student/homeworks/{ids['homework_id']}/questions/{ids['prog_link_id']}/submit",
            json={"answer": {"language": "python", "code": "print(3)"}},
        )
        second = client.post(
            f"/api/student/homeworks/{ids['homework_id']}/questions/{ids['prog_link_id']}/submit",
            json={"answer": {"language": "python", "code": "print(3)"}},
        )
    assert first.status_code == 200
    assert second.status_code == 422

    with Session() as db:
        runs = db.scalars(
            select(HomeworkSubmission).where(
                HomeworkSubmission.homework_question_id == ids["prog_link_id"],
                HomeworkSubmission.kind == "RUN",
            )
        ).all()
        submits = db.scalars(
            select(HomeworkSubmission).where(
                HomeworkSubmission.homework_question_id == ids["prog_link_id"],
                HomeworkSubmission.kind == "SUBMIT",
            )
        ).all()
        assert len(runs) == 1
        assert len(submits) == 1

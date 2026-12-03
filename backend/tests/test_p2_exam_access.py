"""P2: schedule window, assignees, publish channels, exam-code entry."""
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.exam_entry_routes import router as entry_router
from app.exam_models import Exam, ExamAccessChannel, ExamParticipant, ExamQuestion
from app.exam_publish_routes import router as publish_router
from app.exam_routes import router as exam_router
from app.models import User
from app.org_models import ClassMember, ClassRoom, Organization
from app.org_routes import router as org_router
from app.question_models import Question
from app.security import current_user, hash_password


def _setup():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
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
        outsider = User(
            username="outsider",
            email="out@example.com",
            password_hash=hash_password("password123"),
            role="student",
            org_id=1,
        )
        db.add_all([org, admin, student, outsider])
        db.flush()
        question = Question(
            question_code="P2-1",
            type="TRUE_FALSE",
            title="t",
            content="c",
            difficulty="EASY",
            answer=True,
            created_by=admin.id,
        )
        db.add(question)
        db.flush()
        now = datetime.now(timezone.utc)
        exam = Exam(
            title="P2 Exam",
            duration_minutes=60,
            status="DRAFT",
            org_id=1,
            created_by=admin.id,
            starts_at=now - timedelta(minutes=5),
            ends_at=now + timedelta(hours=2),
        )
        db.add(exam)
        db.flush()
        db.add(ExamQuestion(exam_id=exam.id, question_id=question.id, position=1, score=5))
        room = ClassRoom(org_id=1, name="软件一班", created_by=admin.id)
        db.add(room)
        db.flush()
        db.add(ClassMember(class_id=room.id, user_id=student.id))
        ids = {
            "admin_id": admin.id,
            "student_id": student.id,
            "outsider_id": outsider.id,
            "exam_id": exam.id,
            "class_id": room.id,
        }
        db.commit()

    app = FastAPI()
    app.include_router(exam_router)
    app.include_router(org_router)
    app.include_router(publish_router)
    app.include_router(entry_router)

    def override_db():
        with TestingSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    return app, TestingSession, engine, ids


def test_publish_rejects_ended_schedule():
    app, TestingSession, engine, ids = _setup()
    client = TestClient(app)

    def as_admin():
        with TestingSession() as db:
            return db.get(User, ids["admin_id"])

    app.dependency_overrides[current_user] = as_admin
    from app.security import require_admin

    app.dependency_overrides[require_admin] = as_admin

    with TestingSession() as db:
        exam = db.get(Exam, ids["exam_id"])
        assert exam is not None
        exam.starts_at = datetime.now(timezone.utc) - timedelta(hours=2)
        exam.ends_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.commit()

    rejected = client.post(f"/exams/{ids['exam_id']}/publish")
    assert rejected.status_code == 422
    assert "结束时间必须晚于当前时间" in rejected.json()["detail"]

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_publish_snapshots_participants_and_code_entry():
    app, TestingSession, engine, ids = _setup()
    client = TestClient(app)

    def as_admin():
        with TestingSession() as db:
            return db.get(User, ids["admin_id"])

    def as_student():
        with TestingSession() as db:
            return db.get(User, ids["student_id"])

    def as_outsider():
        with TestingSession() as db:
            return db.get(User, ids["outsider_id"])

    app.dependency_overrides[current_user] = as_admin
    from app.security import require_admin

    app.dependency_overrides[require_admin] = as_admin

    assigned = client.put(
        f"/exams/{ids['exam_id']}/assignees",
        json={"user_ids": [], "class_ids": [ids["class_id"]]},
    )
    assert assigned.status_code == 200
    assert any(item["class_id"] == ids["class_id"] for item in assigned.json())

    published = client.post(f"/exams/{ids['exam_id']}/publish")
    assert published.status_code == 200
    body = published.json()
    assert body["participant_count"] == 1
    assert len(body["access_channels"]) >= 2
    code = body["access_channels"][0]["exam_code"]
    token = body["access_channels"][0]["entry_token"]
    assert token

    with TestingSession() as db:
        assert db.scalar(select(ExamParticipant).where(ExamParticipant.user_id == ids["student_id"])) is not None
        assert db.scalar(select(ExamAccessChannel).where(ExamAccessChannel.exam_code == code)) is not None

    app.dependency_overrides[current_user] = as_student
    ok = client.post("/exam-entries/by-code", json={"exam_code": code})
    assert ok.status_code == 200
    assert ok.json()["exam_id"] == ids["exam_id"]

    by_token = client.get(f"/exam-entries/{token}")
    assert by_token.status_code == 200

    app.dependency_overrides[current_user] = as_outsider
    denied = client.post("/exam-entries/by-code", json={"exam_code": code})
    assert denied.status_code == 403

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_late_class_member_can_enter_while_exam_open():
    """Students who join an assigned class after publish may enter while the window is open."""
    app, TestingSession, engine, ids = _setup()
    client = TestClient(app)

    def as_admin():
        with TestingSession() as db:
            return db.get(User, ids["admin_id"])

    def as_outsider():
        with TestingSession() as db:
            return db.get(User, ids["outsider_id"])

    app.dependency_overrides[current_user] = as_admin
    from app.security import require_admin

    app.dependency_overrides[require_admin] = as_admin

    assigned = client.put(
        f"/exams/{ids['exam_id']}/assignees",
        json={"user_ids": [], "class_ids": [ids["class_id"]]},
    )
    assert assigned.status_code == 200
    published = client.post(f"/exams/{ids['exam_id']}/publish")
    assert published.status_code == 200
    code = published.json()["access_channels"][0]["exam_code"]

    # outsider was not in the class at publish time
    with TestingSession() as db:
        assert (
            db.scalar(
                select(ExamParticipant.id).where(
                    ExamParticipant.exam_id == ids["exam_id"],
                    ExamParticipant.user_id == ids["outsider_id"],
                )
            )
            is None
        )

    app.dependency_overrides[current_user] = as_outsider
    before_join = client.get("/exams")
    assert before_join.status_code == 200
    assert all(item["id"] != ids["exam_id"] for item in before_join.json()["items"])

    denied = client.post("/exam-entries/by-code", json={"exam_code": code})
    assert denied.status_code == 403

    with TestingSession() as db:
        db.add(ClassMember(class_id=ids["class_id"], user_id=ids["outsider_id"]))
        db.commit()

    listed = client.get("/exams")
    assert listed.status_code == 200
    assert any(item["id"] == ids["exam_id"] for item in listed.json()["items"])

    ok = client.post("/exam-entries/by-code", json={"exam_code": code})
    assert ok.status_code == 200, ok.text
    assert ok.json()["exam_id"] == ids["exam_id"]

    with TestingSession() as db:
        row = db.scalar(
            select(ExamParticipant).where(
                ExamParticipant.exam_id == ids["exam_id"],
                ExamParticipant.user_id == ids["outsider_id"],
            )
        )
        assert row is not None
        assert row.class_id == ids["class_id"]

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_late_class_member_denied_after_exam_ended():
    app, TestingSession, engine, ids = _setup()
    client = TestClient(app)

    def as_admin():
        with TestingSession() as db:
            return db.get(User, ids["admin_id"])

    def as_outsider():
        with TestingSession() as db:
            return db.get(User, ids["outsider_id"])

    app.dependency_overrides[current_user] = as_admin
    from app.security import require_admin

    app.dependency_overrides[require_admin] = as_admin

    client.put(
        f"/exams/{ids['exam_id']}/assignees",
        json={"user_ids": [], "class_ids": [ids["class_id"]]},
    )
    published = client.post(f"/exams/{ids['exam_id']}/publish")
    assert published.status_code == 200
    code = published.json()["access_channels"][0]["exam_code"]

    with TestingSession() as db:
        exam = db.get(Exam, ids["exam_id"])
        assert exam is not None
        exam.ends_at = datetime.now(timezone.utc) - timedelta(minutes=1)
        db.add(ClassMember(class_id=ids["class_id"], user_id=ids["outsider_id"]))
        db.commit()

    app.dependency_overrides[current_user] = as_outsider
    listed = client.get("/exams")
    assert listed.status_code == 200
    assert all(item["id"] != ids["exam_id"] for item in listed.json()["items"])

    denied = client.post("/exam-entries/by-code", json={"exam_code": code})
    assert denied.status_code == 403

    Base.metadata.drop_all(engine)
    engine.dispose()

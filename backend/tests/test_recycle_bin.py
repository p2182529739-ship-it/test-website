"""Soft-delete, recycle-bin restore/purge, and batch operations."""

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.exam_models import Exam, ExamQuestion
from app.exam_routes import router as exam_router
from app.models import User
from app.org_models import Organization
from app.question_models import Question
from app.question_routes import router as question_router
from app.recycle_routes import router as recycle_router
from app.security import current_user, hash_password, require_admin


def _setup(*, with_exam_link: bool = False):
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
        db.add_all([org, admin])
        db.flush()
        q = Question(
            question_code="RB-Q1",
            type="SINGLE_CHOICE",
            title="回收站题目",
            content="题干\nA. 1\nB. 2",
            difficulty="EASY",
            answer="A",
            created_by=admin.id,
        )
        q2 = Question(
            question_code="RB-Q2",
            type="SINGLE_CHOICE",
            title="第二题",
            content="题干2\nA. 1\nB. 2",
            difficulty="EASY",
            answer="B",
            created_by=admin.id,
        )
        exam = Exam(
            title="回收站考试",
            description="desc",
            duration_minutes=60,
            status="DRAFT",
            org_id=1,
            created_by=admin.id,
        )
        exam2 = Exam(
            title="第二场考试",
            description="desc2",
            duration_minutes=45,
            status="DRAFT",
            org_id=1,
            created_by=admin.id,
        )
        db.add_all([q, q2, exam, exam2])
        db.flush()
        if with_exam_link:
            db.add(ExamQuestion(exam_id=exam.id, question_id=q.id, position=1, score=5))
        db.commit()
        ids = {
            "admin_id": admin.id,
            "q_id": q.id,
            "q2_id": q2.id,
            "exam_id": exam.id,
            "exam2_id": exam2.id,
        }

    app = FastAPI()
    app.include_router(question_router, prefix="/api")
    app.include_router(exam_router, prefix="/api")
    app.include_router(recycle_router, prefix="/api")

    def override_db():
        with TestingSession() as db:
            yield db

    def override_admin():
        with TestingSession() as db:
            return db.get(User, ids["admin_id"])

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = override_admin
    app.dependency_overrides[require_admin] = override_admin
    return TestClient(app), TestingSession, ids


def test_soft_delete_question_and_restore():
    client, Session, ids = _setup()
    q_id = ids["q_id"]

    assert client.delete(f"/api/questions/{q_id}").status_code == 204
    assert client.get(f"/api/questions/{q_id}").status_code == 404

    listed = client.get("/api/questions").json()
    assert all(item["id"] != q_id for item in listed["items"])

    bin_page = client.get("/api/admin/recycle-bin", params={"item_type": "question"}).json()
    assert bin_page["total"] == 1
    assert bin_page["items"][0]["id"] == q_id

    assert client.post(f"/api/admin/recycle-bin/questions/{q_id}/restore").status_code == 200
    assert client.get(f"/api/questions/{q_id}").status_code == 200

    with Session() as db:
        q = db.get(Question, q_id)
        assert q is not None
        assert q.deleted_at is None


def test_referenced_question_can_soft_delete_but_not_purge():
    """Exam/practice history uses snapshots; soft-delete is allowed, purge is not."""
    client, Session, ids = _setup(with_exam_link=True)
    q_id = ids["q_id"]

    resp = client.delete(f"/api/questions/{q_id}")
    assert resp.status_code == 204, resp.text
    assert client.get(f"/api/questions/{q_id}").status_code == 404

    batch = client.post("/api/questions/batch-delete", json={"ids": [ids["q2_id"]]}).json()
    assert ids["q2_id"] in batch["succeeded"]
    assert batch["failed"] == []

    purge = client.delete(f"/api/admin/recycle-bin/questions/{q_id}")
    assert purge.status_code == 409
    assert "permanently deleted" in purge.json()["detail"]

    with Session() as db:
        q = db.get(Question, q_id)
        assert q is not None
        assert q.deleted_at is not None


def test_soft_delete_exam_and_purge():
    client, Session, ids = _setup()
    exam_id = ids["exam_id"]

    assert client.delete(f"/api/exams/{exam_id}").status_code == 204
    assert client.get(f"/api/exams/{exam_id}").status_code == 404

    bin_page = client.get("/api/admin/recycle-bin", params={"item_type": "exam"}).json()
    assert any(item["id"] == exam_id for item in bin_page["items"])

    assert client.delete(f"/api/admin/recycle-bin/exams/{exam_id}").status_code == 204
    with Session() as db:
        assert db.get(Exam, exam_id) is None


def test_batch_delete_and_recycle_restore():
    client, _, ids = _setup()
    q_ids = [ids["q_id"], ids["q2_id"]]
    exam_ids = [ids["exam_id"], ids["exam2_id"]]

    q_batch = client.post("/api/questions/batch-delete", json={"ids": q_ids}).json()
    assert sorted(q_batch["succeeded"]) == sorted(q_ids)
    assert q_batch["failed"] == []

    e_batch = client.post("/api/exams/batch-delete", json={"ids": exam_ids}).json()
    assert sorted(e_batch["succeeded"]) == sorted(exam_ids)

    restore = client.post(
        "/api/admin/recycle-bin/batch-restore",
        json={
            "items": [
                {"item_type": "question", "id": ids["q_id"]},
                {"item_type": "exam", "id": ids["exam_id"]},
            ]
        },
    ).json()
    assert sorted(restore["succeeded"]) == sorted([ids["q_id"], ids["exam_id"]])
    assert client.get(f"/api/questions/{ids['q_id']}").status_code == 200
    assert client.get(f"/api/exams/{ids['exam_id']}").status_code == 200


def test_purge_question_without_refs():
    client, Session, ids = _setup()
    q_id = ids["q_id"]
    assert client.delete(f"/api/questions/{q_id}").status_code == 204
    assert client.delete(f"/api/admin/recycle-bin/questions/{q_id}").status_code == 204
    with Session() as db:
        assert db.get(Question, q_id) is None


def test_supervisory_admin_can_purge_exam_with_attempts():
    from datetime import datetime, timezone

    from app.attempt_models import AttemptAnswer, ExamAttempt
    from app.models import Admin, Department

    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        org = Organization(id=1, name="默认组织")
        dept = Department(
            code="SUP",
            name="主管部门",
            is_supervisory=True,
            is_system=True,
            is_active=True,
            sort_order=0,
        )
        other_dept = Department(
            code="TEACH",
            name="教学部",
            is_supervisory=False,
            is_system=False,
            is_active=True,
            sort_order=1,
        )
        db.add_all([org, dept, other_dept])
        db.flush()
        supervisory = User(
            username="sup-admin",
            email="sup@example.com",
            password_hash=hash_password("password123"),
            role="admin",
            org_id=1,
            is_active=True,
        )
        normal = User(
            username="teach-admin",
            email="teach@example.com",
            password_hash=hash_password("password123"),
            role="admin",
            org_id=1,
            is_active=True,
        )
        student = User(
            username="stu1",
            email="stu1@example.com",
            password_hash=hash_password("password123"),
            role="student",
            org_id=1,
        )
        db.add_all([supervisory, normal, student])
        db.flush()
        db.add_all(
            [
                Admin(
                    user_id=supervisory.id,
                    account="sup-admin",
                    real_name="主管",
                    phone="13800000001",
                    id_card="110101199001011234",
                    department_id=dept.id,
                    status="APPROVED",
                ),
                Admin(
                    user_id=normal.id,
                    account="teach-admin",
                    real_name="教师",
                    phone="13800000002",
                    id_card="110101199001011235",
                    department_id=other_dept.id,
                    status="APPROVED",
                ),
            ]
        )
        q = Question(
            question_code="PURGE-Q1",
            type="SINGLE_CHOICE",
            title="题",
            content="题干\nA. 1\nB. 2",
            difficulty="EASY",
            answer="A",
            created_by=supervisory.id,
        )
        exam = Exam(
            title="有作答考试",
            description="d",
            duration_minutes=60,
            status="PUBLISHED",
            org_id=1,
            created_by=supervisory.id,
            deleted_at=datetime.now(timezone.utc),
            deleted_by=supervisory.id,
        )
        db.add_all([q, exam])
        db.flush()
        eq = ExamQuestion(exam_id=exam.id, question_id=q.id, position=1, score=5)
        db.add(eq)
        db.flush()
        attempt = ExamAttempt(
            exam_id=exam.id,
            user_id=student.id,
            status="SUBMITTED",
            max_score=5,
            total_score=5,
            submitted_at=datetime.now(timezone.utc),
        )
        db.add(attempt)
        db.flush()
        db.add(
            AttemptAnswer(
                attempt_id=attempt.id,
                exam_question_id=eq.id,
                answer="A",
                earned_score=5,
                is_correct=True,
            )
        )
        db.commit()
        ids = {
            "sup_id": supervisory.id,
            "normal_id": normal.id,
            "exam_id": exam.id,
            "attempt_id": attempt.id,
        }

    app = FastAPI()
    app.include_router(recycle_router, prefix="/api")

    def override_db():
        with TestingSession() as db:
            yield db

    def as_user(user_id: int):
        def _override():
            with TestingSession() as db:
                return db.get(User, user_id)

        return _override

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = as_user(ids["normal_id"])
    app.dependency_overrides[require_admin] = as_user(ids["normal_id"])
    client = TestClient(app)

    blocked = client.delete(f"/api/admin/recycle-bin/exams/{ids['exam_id']}")
    assert blocked.status_code == 409
    assert "attempt records" in blocked.json()["detail"]

    app.dependency_overrides[current_user] = as_user(ids["sup_id"])
    app.dependency_overrides[require_admin] = as_user(ids["sup_id"])
    allowed = client.delete(f"/api/admin/recycle-bin/exams/{ids['exam_id']}")
    assert allowed.status_code == 204, allowed.text
    with TestingSession() as db:
        assert db.get(Exam, ids["exam_id"]) is None
        assert db.get(ExamAttempt, ids["attempt_id"]) is None

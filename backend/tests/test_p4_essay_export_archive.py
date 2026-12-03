"""P4: short-answer grading, score export, and exam archival."""

from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.exam_models import Exam, ExamQuestion
from app.exam_publish_routes import router as publish_router
from app.exam_routes import router as exam_router
from app.grading_routes import router as grading_router
from app.models import User
from app.org_models import Organization
from app.question_models import Question
from app.score_export_routes import router as export_router
from app.security import current_user, hash_password, require_admin
from app.attempt_routes import router as attempt_router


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
        essay = Question(
            question_code="P4-SA-1",
            type="SHORT_ANSWER",
            title="解释指针",
            content="什么是指针？",
            difficulty="MEDIUM",
            answer="指针保存地址",
            explanation="基础概念",
            qa_rubrics=[{"title": "定义", "points": 5, "description": "说出地址"}],
            created_by=admin.id,
        )
        choice = Question(
            question_code="P4-SC-1",
            type="TRUE_FALSE",
            title="判断",
            content="1+1=2",
            difficulty="EASY",
            answer=True,
            created_by=admin.id,
        )
        db.add_all([essay, choice])
        db.flush()
        now = datetime.now(timezone.utc)
        exam = Exam(
            title="P4 Exam",
            duration_minutes=60,
            status="DRAFT",
            org_id=1,
            created_by=admin.id,
            starts_at=now - timedelta(minutes=5),
            ends_at=now + timedelta(hours=2),
        )
        db.add(exam)
        db.flush()
        db.add(ExamQuestion(exam_id=exam.id, question_id=essay.id, position=1, score=10))
        db.add(ExamQuestion(exam_id=exam.id, question_id=choice.id, position=2, score=5))
        ids = {
            "admin_id": admin.id,
            "student_id": student.id,
            "exam_id": exam.id,
            "essay_id": essay.id,
        }
        db.commit()

    app = FastAPI()
    app.include_router(exam_router)
    app.include_router(publish_router)
    app.include_router(attempt_router)
    app.include_router(grading_router)
    app.include_router(export_router)

    def override_db():
        with TestingSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    return app, TestingSession, engine, ids


def test_short_answer_manual_grade_and_export_and_archive():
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
    assert client.post(f"/exams/{ids['exam_id']}/publish").status_code == 200

    app.dependency_overrides[current_user] = as_student
    started = client.post(f"/exams/{ids['exam_id']}/attempts")
    assert started.status_code == 201
    attempt_id = started.json()["id"]

    # Load paper questions to discover exam_question ids via admin list after publish
    app.dependency_overrides[current_user] = as_admin
    from app.exam_question_routes import router as eq_router

    app.include_router(eq_router)
    paper = client.get(f"/exams/{ids['exam_id']}/questions").json()
    essay_link = next(item for item in paper["items"] if item["type"] == "SHORT_ANSWER")
    choice_link = next(item for item in paper["items"] if item["type"] == "TRUE_FALSE")

    app.dependency_overrides[current_user] = as_student
    client.put(
        f"/attempts/{attempt_id}/answers",
        json={"exam_question_id": essay_link["id"], "answer": "指针保存变量地址"},
    )
    client.put(
        f"/attempts/{attempt_id}/answers",
        json={"exam_question_id": choice_link["id"], "answer": True},
    )
    submitted = client.post(f"/attempts/{attempt_id}/submit")
    assert submitted.status_code == 200
    result = submitted.json()
    essay_row = next(item for item in result["answers"] if item["type"] == "SHORT_ANSWER")
    assert essay_row["needs_manual_grading"] is True
    assert essay_row["earned_score"] is None
    choice_row = next(item for item in result["answers"] if item["type"] == "TRUE_FALSE")
    assert choice_row["earned_score"] == 5

    app.dependency_overrides[current_user] = as_admin
    pending = client.get(f"/admin/exams/{ids['exam_id']}/grading").json()
    assert pending["total"] == 1
    graded = client.post(
        "/admin/grading",
        json={
            "attempt_id": attempt_id,
            "exam_question_id": essay_link["id"],
            "earned_score": 8,
            "grader_comment": "基本正确",
        },
    )
    assert graded.status_code == 200
    assert graded.json()["total_score"] == 13

    exported = client.post(f"/admin/exams/{ids['exam_id']}/export?format=csv")
    assert exported.status_code == 200
    job = exported.json()
    assert job["row_count"] == 1
    download = client.get(f"/admin/export-jobs/{job['id']}/download")
    assert download.status_code == 200
    assert "已交卷".encode("utf-8") in download.content

    # Force archive by backdating ends_at
    with TestingSession() as db:
        exam = db.get(Exam, ids["exam_id"])
        exam.ends_at = datetime.now(timezone.utc) - timedelta(days=400)
        db.commit()

    archived = client.post("/admin/exams/archive-due").json()
    assert archived["archived"] >= 1

    app.dependency_overrides[current_user] = as_student
    paper_blocked = client.get(f"/exams/{ids['exam_id']}/questions")
    assert paper_blocked.status_code == 403
    score_only = client.get(f"/attempts/{attempt_id}/result")
    assert score_only.status_code == 200
    assert score_only.json()["answers"] == []
    assert score_only.json()["total_score"] == 13

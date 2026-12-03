"""Actionable analytics: score bands, wrong questions, absent roster."""

from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.analytics_routes import router as analytics_router
from app.attempt_models import AttemptAnswer, ExamAttempt
from app.db import Base, get_db
from app.exam_models import Exam, ExamParticipant, ExamQuestion, ExamQuestionSnapshot
from app.grade_models import StudentExamGrade
from app.models import User
from app.org_models import ClassRoom, Organization, Student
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
        s1 = User(
            username="A001",
            email="a001@students.example.com",
            password_hash=hash_password("password123"),
            role="student",
            org_id=1,
        )
        s2 = User(
            username="A002",
            email="a002@students.example.com",
            password_hash=hash_password("password123"),
            role="student",
            org_id=1,
        )
        db.add_all([admin, s1, s2])
        db.flush()
        room = ClassRoom(org_id=1, name="分析班", created_by=admin.id, created_at=now)
        db.add(room)
        db.flush()
        db.add_all(
            [
                Student(
                    user_id=s1.id,
                    student_no="A001",
                    real_name="甲",
                    phone="13800000001",
                    class_id=room.id,
                ),
                Student(
                    user_id=s2.id,
                    student_no="A002",
                    real_name="乙",
                    phone="13800000002",
                    class_id=room.id,
                ),
            ]
        )
        q = Question(
            question_code="AN-TF-1",
            type="TRUE_FALSE",
            title="对错题",
            content="地球是圆的？",
            difficulty="EASY",
            answer=True,
            created_by=admin.id,
        )
        db.add(q)
        db.flush()
        exam = Exam(
            title="分析考试",
            description=None,
            duration_minutes=60,
            status="PUBLISHED",
            org_id=1,
            starts_at=now - timedelta(hours=3),
            ends_at=now - timedelta(minutes=1),
            scores_published=True,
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
                answer=q.answer,
                explanation=None,
                programming=None,
                qa_rubrics=None,
            )
        )
        db.add_all(
            [
                ExamParticipant(exam_id=exam.id, user_id=s1.id, class_id=room.id),
                ExamParticipant(exam_id=exam.id, user_id=s2.id, class_id=room.id),
            ]
        )
        attempt = ExamAttempt(
            exam_id=exam.id,
            user_id=s1.id,
            status="SUBMITTED",
            started_at=now - timedelta(hours=2),
            submitted_at=now - timedelta(hours=1),
            total_score=10,
            max_score=10,
        )
        db.add(attempt)
        db.flush()
        db.add(
            AttemptAnswer(
                attempt_id=attempt.id,
                exam_question_id=link.id,
                answer=False,
                is_correct=False,
                earned_score=0,
            )
        )
        db.add(
            StudentExamGrade(
                org_id=1,
                user_id=s1.id,
                student_id=None,
                exam_id=exam.id,
                attempt_id=attempt.id,
                exam_title=exam.title,
                class_id=room.id,
                class_name=room.name,
                school_name=None,
                major_name=None,
                student_no="A001",
                student_name="甲",
                attempt_status="SUBMITTED",
                submitted_at=attempt.submitted_at,
                total_score=10,
                max_score=10,
                scoring_status="PUBLISHED",
                objective_score=10,
                subjective_score=0,
                pending_manual_count=0,
                remark=None,
                synced_at=now,
            )
        )
        db.add(
            StudentExamGrade(
                org_id=1,
                user_id=s2.id,
                student_id=None,
                exam_id=exam.id,
                attempt_id=None,
                exam_title=exam.title,
                class_id=room.id,
                class_name=room.name,
                school_name=None,
                major_name=None,
                student_no="A002",
                student_name="乙",
                attempt_status="ABSENT",
                submitted_at=None,
                total_score=None,
                max_score=10,
                scoring_status="ABSENT",
                objective_score=None,
                subjective_score=None,
                pending_manual_count=0,
                remark="未考试",
                synced_at=now,
            )
        )
        db.commit()
        exam_id = exam.id

    app = FastAPI()
    app.include_router(analytics_router, prefix="/api")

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
    return app, exam_id


def test_score_bands_and_absent_and_wrong():
    app, exam_id = _setup()
    client = TestClient(app)

    bands = client.get(f"/api/admin/analytics/exams/{exam_id}/score-bands")
    assert bands.status_code == 200
    body = bands.json()
    assert body["absent_count"] == 1
    assert body["scored_count"] == 1
    assert sum(b["count"] for b in body["bands"]) == 1

    wrong = client.get(f"/api/admin/analytics/exams/{exam_id}/wrong-questions")
    assert wrong.status_code == 200
    items = wrong.json()["items"]
    assert items
    assert items[0]["wrong_rate"] == 100.0

    absent = client.get(f"/api/admin/analytics/exams/{exam_id}/absent")
    assert absent.status_code == 200
    assert absent.json()["total"] == 1
    assert absent.json()["items"][0]["student_no"] == "A002"

    csv_res = client.get(f"/api/admin/analytics/exams/{exam_id}/absent.csv")
    assert csv_res.status_code == 200
    assert "A002" in csv_res.text

    classes = client.get(f"/api/admin/analytics/exams/{exam_id}/classes")
    assert classes.status_code == 200
    row = classes.json()["classes"][0]
    assert row["absent_count"] == 1
    assert row["submitted_count"] == 1

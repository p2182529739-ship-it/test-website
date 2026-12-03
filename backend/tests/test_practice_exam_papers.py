"""Practice by finished exam paper: eligibility, order, modes, no exam grades."""

from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.attempt_models import ExamAttempt
from app.db import Base, get_db
from app.exam_models import Exam, ExamQuestion
from app.grade_models import StudentExamGrade
from app.models import User
from app.org_models import Organization
from app.practice_models import PracticeAnswer, PracticeSession
from app.practice_routes import router as practice_router
from app.question_models import Question
from app.security import current_user, hash_password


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
        other = User(
            username="other",
            email="other@example.com",
            password_hash=hash_password("password123"),
            role="student",
            org_id=1,
        )
        db.add_all([org, admin, student, other])
        db.flush()

        questions = []
        for index in range(1, 5):
            q = Question(
                question_code=f"PAPER-{index}",
                type="SINGLE_CHOICE",
                title=f"卷题{index}",
                content=f"题干{index}\nA. 1\nB. 2\nC. 3\nD. 4",
                difficulty="EASY",
                answer="A",
                explanation=f"解析{index}",
                created_by=admin.id,
            )
            questions.append(q)
        essay = Question(
            question_code="PAPER-ESSAY",
            type="SHORT_ANSWER",
            title="简答题",
            content="请简述",
            difficulty="MEDIUM",
            answer="参考",
            explanation=None,
            created_by=admin.id,
        )
        questions.append(essay)
        db.add_all(questions)
        db.flush()

        exam = Exam(
            title="期中卷",
            description=None,
            duration_minutes=45,
            status="PUBLISHED",
            org_id=1,
            starts_at=now - timedelta(days=1),
            ends_at=now + timedelta(days=1),
            scores_published=True,
            created_by=admin.id,
        )
        db.add(exam)
        db.flush()

        # Paper order: q2, q1, essay, q3 — practice should keep live order and skip essay.
        order = [questions[1], questions[0], essay, questions[2]]
        for position, question in enumerate(order, start=1):
            db.add(
                ExamQuestion(
                    exam_id=exam.id,
                    question_id=question.id,
                    position=position,
                    score=5,
                )
            )

        attempt = ExamAttempt(
            exam_id=exam.id,
            user_id=student.id,
            status="SUBMITTED",
            started_at=now - timedelta(hours=2),
            submitted_at=now - timedelta(hours=1),
            total_score=10,
            max_score=20,
        )
        db.add(attempt)
        db.flush()

        grade = StudentExamGrade(
            org_id=1,
            exam_id=exam.id,
            user_id=student.id,
            attempt_id=attempt.id,
            exam_title=exam.title,
            student_no="S001",
            student_name="学生",
            attempt_status="SUBMITTED",
            submitted_at=attempt.submitted_at,
            scoring_status="PUBLISHED",
            total_score=10,
            max_score=20,
            objective_score=10,
            subjective_score=0,
            pending_manual_count=0,
        )
        db.add(grade)

        # Soft-delete one practiceable question after the exam (q3).
        questions[2].deleted_at = now

        unfinished = Exam(
            title="未交卷",
            description=None,
            duration_minutes=30,
            status="PUBLISHED",
            org_id=1,
            starts_at=now - timedelta(hours=1),
            ends_at=now + timedelta(hours=2),
            created_by=admin.id,
        )
        db.add(unfinished)
        db.flush()
        db.add(
            ExamQuestion(
                exam_id=unfinished.id,
                question_id=questions[3].id,
                position=1,
                score=5,
            )
        )
        db.add(
            ExamAttempt(
                exam_id=unfinished.id,
                user_id=student.id,
                status="IN_PROGRESS",
                started_at=now - timedelta(minutes=10),
                submitted_at=None,
                total_score=None,
                max_score=5,
            )
        )

        db.commit()
        ids = {
            "admin_id": admin.id,
            "student_id": student.id,
            "other_id": other.id,
            "exam_id": exam.id,
            "unfinished_exam_id": unfinished.id,
            "q_ids": [q.id for q in questions],
            "attempt_id": attempt.id,
            "grade_id": grade.id,
        }

    app = FastAPI()
    app.include_router(practice_router)

    def override_db():
        with TestingSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    return app, TestingSession, engine, ids


def test_exam_paper_practice_eligibility_order_modes_and_grades():
    app, TestingSession, engine, ids = _setup()
    client = TestClient(app)

    def as_student():
        with TestingSession() as db:
            return db.get(User, ids["student_id"])

    def as_other():
        with TestingSession() as db:
            return db.get(User, ids["other_id"])

    app.dependency_overrides[current_user] = as_other
    assert client.get("/student/practice/exam-papers").json() == []
    denied = client.get(f"/student/practice/exam-papers/{ids['exam_id']}")
    assert denied.status_code == 403

    app.dependency_overrides[current_user] = as_student
    papers = client.get("/student/practice/exam-papers").json()
    assert len(papers) == 1
    assert papers[0]["exam_id"] == ids["exam_id"]
    assert papers[0]["title"] == "期中卷"
    # 4 paper slots; essay unsupported + one deleted => 2 practiceable
    assert papers[0]["question_count"] == 4
    assert papers[0]["practiceable_count"] == 2

    unfinished = client.get(
        f"/student/practice/exam-papers/{ids['unfinished_exam_id']}"
    )
    assert unfinished.status_code == 403

    detail = client.get(f"/student/practice/exam-papers/{ids['exam_id']}").json()
    assert detail["practiceable_count"] == 2
    assert detail["skipped_count"] == 2
    assert [q["practiceable"] for q in detail["questions"]] == [
        True,
        True,
        False,
        False,
    ]
    assert detail["questions"][0]["question_id"] == ids["q_ids"][1]
    assert detail["questions"][1]["question_id"] == ids["q_ids"][0]

    brush = client.post(
        f"/student/practice/exam-papers/{ids['exam_id']}/start",
        json={"mode": "BRUSH"},
    )
    assert brush.status_code == 201
    brush_body = brush.json()
    assert brush_body["feedback_mode"] == "IMMEDIATE"
    assert brush_body["source_exam_id"] == ids["exam_id"]
    assert brush_body["actual_count"] == 2
    assert brush_body["skipped_unavailable_count"] == 2
    assert [q["question_id"] for q in brush_body["questions"]] == [
        ids["q_ids"][1],
        ids["q_ids"][0],
    ]
    assert brush_body["time_limit_seconds"] is None

    mock = client.post(
        f"/student/practice/exam-papers/{ids['exam_id']}/start",
        json={"mode": "MOCK", "use_exam_duration": True},
    )
    assert mock.status_code == 201
    mock_body = mock.json()
    assert mock_body["feedback_mode"] == "END"
    assert mock_body["time_limit_seconds"] == 45 * 60
    assert mock_body["source_exam_id"] == ids["exam_id"]

    with TestingSession() as db:
        sessions = db.scalars(
            select(PracticeSession).where(
                PracticeSession.user_id == ids["student_id"],
                PracticeSession.source_exam_id == ids["exam_id"],
            )
        ).all()
        assert len(sessions) == 2
        # Previous brush session auto-finished when mock started.
        statuses = {s.status for s in sessions}
        assert statuses == {"FINISHED", "IN_PROGRESS"}

        answers = db.scalars(
            select(PracticeAnswer)
            .where(PracticeAnswer.session_id == mock_body["id"])
            .order_by(PracticeAnswer.position)
        ).all()
        assert [a.question_id for a in answers] == [ids["q_ids"][1], ids["q_ids"][0]]

        attempt = db.get(ExamAttempt, ids["attempt_id"])
        assert attempt is not None
        assert attempt.total_score == 10
        assert attempt.status == "SUBMITTED"

        grade = db.get(StudentExamGrade, ids["grade_id"])
        assert grade is not None
        assert grade.total_score == 10
        assert grade.scoring_status == "PUBLISHED"

        # Still only the original finished attempt; practice did not create another.
        all_attempts = db.scalars(
            select(ExamAttempt).where(
                ExamAttempt.user_id == ids["student_id"],
                ExamAttempt.exam_id == ids["exam_id"],
            )
        ).all()
        assert len(all_attempts) == 1

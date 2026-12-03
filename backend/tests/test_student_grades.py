"""Student exam grade projection: upsert, list, snapshot paper review."""

from datetime import datetime, timedelta, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.attempt_models import AttemptAnswer, ExamAttempt
from app.attempt_routes import finalize_attempt, router as attempt_router
from app.db import Base, get_db
from app.exam_models import Exam, ExamQuestion, ExamQuestionSnapshot
from app.exam_routes import router as exam_router
from app.grade_models import StudentExamGrade
from app.grade_projection import upsert_student_exam_grade
from app.grade_routes import router as grade_router
from app.grading_routes import router as grading_router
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
        student_user = User(
            username="S001",
            email="s001@students.example.com",
            password_hash=hash_password("password123"),
            role="student",
            org_id=1,
        )
        db.add_all([admin, student_user])
        db.flush()
        classroom = ClassRoom(
            org_id=1, name="一班", created_by=admin.id, created_at=now
        )
        db.add(classroom)
        db.flush()
        profile = Student(
            user_id=student_user.id,
            student_no="S001",
            real_name="张三",
            phone="13800000001",
            class_id=classroom.id,
        )
        db.add(profile)
        q_obj = Question(
            question_code="G-TF-1",
            type="TRUE_FALSE",
            title="客观题",
            content="1+1=2？",
            difficulty="EASY",
            answer=True,
            created_by=admin.id,
        )
        q_sa = Question(
            question_code="G-SA-1",
            type="SHORT_ANSWER",
            title="主观题",
            content="简述栈",
            difficulty="MEDIUM",
            answer="LIFO",
            created_by=admin.id,
        )
        db.add_all([q_obj, q_sa])
        db.flush()
        exam = Exam(
            title="成绩投影考试",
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
        link_obj = ExamQuestion(
            exam_id=exam.id, question_id=q_obj.id, position=1, score=5
        )
        link_sa = ExamQuestion(
            exam_id=exam.id, question_id=q_sa.id, position=2, score=10
        )
        db.add_all([link_obj, link_sa])
        db.flush()
        db.add_all(
            [
                ExamQuestionSnapshot(
                    exam_question_id=link_obj.id,
                    question_code=q_obj.question_code,
                    type=q_obj.type,
                    title=q_obj.title,
                    content=q_obj.content,
                    difficulty=q_obj.difficulty,
                    answer=q_obj.answer,
                    explanation=None,
                    programming=None,
                    qa_rubrics=None,
                ),
                ExamQuestionSnapshot(
                    exam_question_id=link_sa.id,
                    question_code=q_sa.question_code,
                    type=q_sa.type,
                    title=q_sa.title,
                    content="快照题干-简述栈",
                    difficulty=q_sa.difficulty,
                    answer=q_sa.answer,
                    explanation="后进先出",
                    programming=None,
                    qa_rubrics=None,
                ),
            ]
        )
        attempt = ExamAttempt(
            exam_id=exam.id,
            user_id=student_user.id,
            status="IN_PROGRESS",
            started_at=now - timedelta(minutes=10),
            submitted_at=None,
            total_score=None,
            max_score=15,
        )
        db.add(attempt)
        db.flush()
        db.add(
            AttemptAnswer(
                attempt_id=attempt.id,
                exam_question_id=link_obj.id,
                answer=True,
            )
        )
        db.add(
            AttemptAnswer(
                attempt_id=attempt.id,
                exam_question_id=link_sa.id,
                answer="后进先出结构",
            )
        )
        db.commit()
        ids = {
            "admin_id": admin.id,
            "student_id": student_user.id,
            "exam_id": exam.id,
            "attempt_id": attempt.id,
            "link_sa_id": link_sa.id,
            "q_sa_id": q_sa.id,
        }

    app = FastAPI()
    app.include_router(attempt_router, prefix="/api")
    app.include_router(exam_router, prefix="/api")
    app.include_router(grading_router, prefix="/api")
    app.include_router(grade_router, prefix="/api")

    def _override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    state = {"actor": "admin"}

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


def test_finalize_upserts_grade_projection():
    app, Session, ids, _state = _setup()
    with Session() as db:
        attempt = db.get(ExamAttempt, ids["attempt_id"])
        finalize_attempt(db, attempt, timed_out=False)
        grade = db.scalar(
            select(StudentExamGrade).where(
                StudentExamGrade.attempt_id == ids["attempt_id"]
            )
        )
        assert grade is not None
        assert grade.user_id == ids["student_id"]
        assert grade.exam_id == ids["exam_id"]
        assert grade.student_no == "S001"
        assert grade.student_name == "张三"
        assert grade.attempt_status == "SUBMITTED"
        assert grade.total_score == 5  # objective only; short answer pending
        assert grade.pending_manual_count == 1
        assert grade.scoring_status == "PENDING_GRADE"
        assert grade.exam_title == "成绩投影考试"


def test_manual_grade_and_publish_sync_projection():
    app, Session, ids, state = _setup()
    client = TestClient(app)
    with Session() as db:
        attempt = db.get(ExamAttempt, ids["attempt_id"])
        finalize_attempt(db, attempt, timed_out=False)

    state["actor"] = "admin"
    graded = client.post(
        "/api/admin/grading",
        json={
            "attempt_id": ids["attempt_id"],
            "exam_question_id": ids["link_sa_id"],
            "earned_score": 8,
            "grader_comment": "基本正确",
        },
    )
    assert graded.status_code == 200, graded.text

    with Session() as db:
        grade = db.scalar(
            select(StudentExamGrade).where(
                StudentExamGrade.attempt_id == ids["attempt_id"]
            )
        )
        assert grade is not None
        assert grade.total_score == 13
        assert grade.pending_manual_count == 0
        assert grade.scoring_status == "GRADED"

    published = client.post(f"/api/exams/{ids['exam_id']}/publish-scores")
    assert published.status_code == 200
    with Session() as db:
        grade = db.scalar(
            select(StudentExamGrade).where(
                StudentExamGrade.attempt_id == ids["attempt_id"]
            )
        )
        assert grade.scoring_status == "PUBLISHED"


def test_admin_list_and_paper_uses_snapshot():
    app, Session, ids, state = _setup()
    client = TestClient(app)
    with Session() as db:
        attempt = db.get(ExamAttempt, ids["attempt_id"])
        finalize_attempt(db, attempt, timed_out=False)
        # Mutate live bank question — paper review must keep snapshot stem.
        q = db.get(Question, ids["q_sa_id"])
        q.content = "题库已改写的题干"
        q.title = "改后标题"
        db.commit()

    state["actor"] = "admin"
    listed = client.get(f"/api/admin/students/{ids['student_id']}/grades")
    assert listed.status_code == 200
    body = listed.json()
    assert body["total"] == 1
    assert body["items"][0]["exam_title"] == "成绩投影考试"
    assert body["items"][0]["attempt_id"] == ids["attempt_id"]

    paper = client.get(
        f"/api/admin/students/{ids['student_id']}/grades/{ids['attempt_id']}"
    )
    assert paper.status_code == 200
    detail = paper.json()
    sa = next(q for q in detail["questions"] if q["type"] == "SHORT_ANSWER")
    assert sa["content"] == "快照题干-简述栈"
    assert "题库已改写" not in sa["content"]
    assert sa["student_answer"] == "后进先出结构"
    assert sa["explanation"] == "后进先出"

    scores = client.get(f"/api/admin/exams/{ids['exam_id']}/scores")
    assert scores.status_code == 200
    assert scores.json()["total"] == 1
    assert scores.json()["items"][0]["student_no"] == "S001"


def test_upsert_idempotent():
    _app, Session, ids, _state = _setup()
    with Session() as db:
        attempt = db.get(ExamAttempt, ids["attempt_id"])
        finalize_attempt(db, attempt, timed_out=False)
        attempt = db.get(ExamAttempt, ids["attempt_id"])
        upsert_student_exam_grade(db, attempt)
        upsert_student_exam_grade(db, attempt)
        db.commit()
        rows = db.scalars(
            select(StudentExamGrade).where(
                StudentExamGrade.user_id == ids["student_id"],
                StudentExamGrade.exam_id == ids["exam_id"],
            )
        ).all()
        assert len(rows) == 1

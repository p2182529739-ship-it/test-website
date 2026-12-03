"""P3.1: solo bank practice, stats, wrong-book master."""

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.models import User
from app.org_models import Organization
from app.practice_models import PracticeQuestionStat, PracticeWrongItem
from app.practice_routes import router as practice_router
from app.question_models import ExamCategory, LearningStage, Question, QuestionTag, Tag  # noqa: F401
from app.security import current_user, hash_password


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
        tag = Tag(name="基础", full_path="基础", depth=0, sort_order=1, is_active=True)
        db.add(tag)
        db.flush()
        q_obj = Question(
            question_code="SOLO-1",
            type="SINGLE_CHOICE",
            title="客观题",
            content="题干\nA. 对\nB. 错",
            difficulty="EASY",
            answer="A",
            explanation="选A",
            created_by=admin.id,
        )
        q_prog = Question(
            question_code="SOLO-2",
            type="PROGRAMMING",
            title="编程题",
            content="写个函数",
            difficulty="MEDIUM",
            answer=None,
            created_by=admin.id,
        )
        db.add_all([q_obj, q_prog])
        db.flush()
        db.add(QuestionTag(question_id=q_obj.id, tag_id=tag.id))
        db.add(QuestionTag(question_id=q_prog.id, tag_id=tag.id))
        ids = {
            "student_id": student.id,
            "obj_id": q_obj.id,
            "prog_id": q_prog.id,
            "tag_id": tag.id,
        }
        db.commit()

    app = FastAPI()
    app.include_router(practice_router, prefix="/api")

    def override_db():
        with TestingSession() as db:
            yield db

    def as_student():
        with TestingSession() as db:
            return db.get(User, ids["student_id"])

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = as_student
    return app, TestingSession, engine, ids


def test_bank_list_includes_programming_by_default_and_objective_only():
    app, TestingSession, engine, ids = _setup()
    client = TestClient(app)

    all_bank = client.get("/api/student/practice/questions")
    assert all_bank.status_code == 200
    assert all_bank.json()["total"] == 2

    objective = client.get("/api/student/practice/questions", params={"objective_only": True})
    assert objective.status_code == 200
    assert objective.json()["total"] == 1
    assert objective.json()["items"][0]["type"] == "SINGLE_CHOICE"

    engine.dispose()


def test_solo_submit_updates_stats_and_wrong_master():
    app, TestingSession, engine, ids = _setup()
    client = TestClient(app)
    qid = ids["obj_id"]

    wrong = client.post(
        f"/api/student/practice/questions/{qid}/submit",
        json={"answer": "B"},
    )
    assert wrong.status_code == 200, wrong.text
    assert wrong.json()["is_correct"] is False
    assert wrong.json()["revealed"] is True
    assert wrong.json()["status"] == "ATTEMPTED"

    with TestingSession() as db:
        wrong_item = db.scalar(
            select(PracticeWrongItem).where(PracticeWrongItem.question_id == qid)
        )
        assert wrong_item is not None
        assert wrong_item.mastered_at is None

    listed = client.get("/api/student/practice/wrong-questions")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1

    ok = client.post(
        f"/api/student/practice/questions/{qid}/submit",
        json={"answer": "A"},
    )
    assert ok.status_code == 200
    assert ok.json()["is_correct"] is True
    assert ok.json()["status"] == "MASTERED"

    listed_after = client.get("/api/student/practice/wrong-questions")
    assert listed_after.json()["total"] == 0

    with TestingSession() as db:
        stat = db.scalar(
            select(PracticeQuestionStat).where(PracticeQuestionStat.question_id == qid)
        )
        assert stat is not None
        assert stat.status == "MASTERED"
        assert stat.correct_count >= 1

    engine.dispose()


def test_manual_master_wrong_question():
    app, TestingSession, engine, ids = _setup()
    client = TestClient(app)
    qid = ids["obj_id"]

    client.post(f"/api/student/practice/questions/{qid}/submit", json={"answer": "B"})
    mastered = client.post(f"/api/student/practice/wrong-questions/{qid}/master")
    assert mastered.status_code == 204
    listed = client.get("/api/student/practice/wrong-questions")
    assert listed.json()["total"] == 0

    engine.dispose()

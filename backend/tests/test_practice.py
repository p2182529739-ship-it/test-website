"""P3: student practice sessions, answer reveal rules, and wrong-book."""

from datetime import datetime, timezone
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.models import User
from app.org_models import Organization
from app.practice_models import PracticeAnswer, PracticeSession
from app.practice_routes import router as practice_router
from app.question_models import ProgrammingProblem, Question, QuestionTag, Tag, TestCase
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
        other = User(
            username="other",
            email="other@example.com",
            password_hash=hash_password("password123"),
            role="student",
            org_id=1,
        )
        db.add_all([org, admin, student, other])
        db.flush()

        root = Tag(
            name="C语言",
            full_path="C语言",
            depth=0,
            sort_order=1,
            is_active=True,
        )
        db.add(root)
        db.flush()
        child = Tag(
            name="指针",
            parent_id=root.id,
            full_path="C语言 / 指针",
            depth=1,
            sort_order=1,
            is_active=True,
        )
        db.add(child)
        db.flush()

        questions = []
        for index in range(1, 6):
            question = Question(
                question_code=f"P3-{index}",
                type="SINGLE_CHOICE",
                title=f"题{index}",
                content=f"题干{index}\nA. 1\nB. 2\nC. 3\nD. 4",
                difficulty="EASY" if index <= 3 else "MEDIUM",
                answer="A",
                explanation=f"解析{index}",
                created_by=admin.id,
            )
            questions.append(question)
        db.add_all(questions)
        db.flush()
        for question in questions[:3]:
            db.add(QuestionTag(question_id=question.id, tag_id=child.id))
        for question in questions[3:]:
            db.add(QuestionTag(question_id=question.id, tag_id=root.id))
        ids = {
            "admin_id": admin.id,
            "student_id": student.id,
            "other_id": other.id,
            "root_id": root.id,
            "child_id": child.id,
            "q_ids": [q.id for q in questions],
        }
        db.commit()

    app = FastAPI()
    app.include_router(practice_router)

    def override_db():
        with TestingSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    return app, TestingSession, engine, ids


def test_practice_flow_immediate_and_wrong_book():
    app, TestingSession, engine, ids = _setup()
    client = TestClient(app)

    def as_student():
        with TestingSession() as db:
            return db.get(User, ids["student_id"])

    def as_admin():
        with TestingSession() as db:
            return db.get(User, ids["admin_id"])

    def as_other():
        with TestingSession() as db:
            return db.get(User, ids["other_id"])

    app.dependency_overrides[current_user] = as_admin
    assert client.get("/student/practice/modules").status_code == 403

    app.dependency_overrides[current_user] = as_student
    modules = client.get("/student/practice/modules").json()
    assert modules
    root = next(item for item in modules if item["id"] == ids["root_id"])
    assert root["question_count"] == 5
    child = root["children"][0]
    assert child["id"] == ids["child_id"]
    assert child["question_count"] == 3

    preview = client.get(
        "/student/practice/preview",
        params={"tag_id": ids["child_id"], "count": 10},
    ).json()
    assert preview["available_count"] == 3

    too_many = client.post(
        "/student/practice/sessions",
        json={
            "tag_id": ids["child_id"],
            "count": 30,
            "feedback_mode": "IMMEDIATE",
        },
    )
    assert too_many.status_code == 422
    assert too_many.json()["detail"]["available_count"] == 3

    created = client.post(
        "/student/practice/sessions",
        json={
            "tag_id": ids["child_id"],
            "count": 2,
            "feedback_mode": "IMMEDIATE",
        },
    )
    assert created.status_code == 201
    session = created.json()
    assert session["actual_count"] == 2
    assert session["status"] == "IN_PROGRESS"
    assert all(q["correct_answer"] is None for q in session["questions"])
    assert all(q["explanation"] is None for q in session["questions"])
    session_id = session["id"]

    current = client.get("/student/practice/sessions/current").json()
    assert current["id"] == session_id

    first = session["questions"][0]
    wrong = client.post(
        f"/student/practice/sessions/{session_id}/answers",
        json={"position": first["position"], "answer": "B"},
    )
    assert wrong.status_code == 200
    body = wrong.json()
    assert body["revealed"] is True
    assert body["is_correct"] is False
    assert body["correct_answer"] == "A"
    assert body["explanation"] is not None

    locked = client.post(
        f"/student/practice/sessions/{session_id}/answers",
        json={"position": first["position"], "answer": "A"},
    )
    assert locked.status_code == 409

    second = session["questions"][1]
    client.post(
        f"/student/practice/sessions/{session_id}/answers",
        json={"position": second["position"], "answer": "A"},
    )
    finished = client.post(f"/student/practice/sessions/{session_id}/finish")
    assert finished.status_code == 200
    result = finished.json()
    assert result["status"] == "FINISHED"
    assert result["wrong_count"] == 1
    assert result["correct_count"] == 1
    assert result["accuracy"] == 0.5
    assert all(q["correct_answer"] is not None for q in result["questions"])

    history = client.get("/student/practice/history").json()
    assert history["total"] == 1

    wrong_book = client.get("/student/practice/wrong-questions").json()
    assert wrong_book["total"] == 1
    assert wrong_book["items"][0]["question_id"] == first["question_id"]
    assert wrong_book["items"][0]["correct_answer"] == "A"

    app.dependency_overrides[current_user] = as_other
    assert (
        client.get(f"/student/practice/sessions/{session_id}").status_code == 404
    )
    assert client.get("/student/practice/wrong-questions").json()["total"] == 0


def test_practice_preview_accepts_empty_filter_strings():
    app, TestingSession, engine, ids = _setup()
    client = TestClient(app)

    def as_student():
        with TestingSession() as db:
            return db.get(User, ids["student_id"])

    app.dependency_overrides[current_user] = as_student
    preview = client.get(
        "/student/practice/preview",
        params={"question_type": "", "difficulty": ""},
    )
    assert preview.status_code == 200
    body = preview.json()
    assert body["available_count"] >= 1
    assert body["question_type"] is None
    assert body["difficulty"] is None


def test_practice_start_finishes_previous_in_progress():
    app, TestingSession, engine, ids = _setup()
    client = TestClient(app)

    def as_student():
        with TestingSession() as db:
            return db.get(User, ids["student_id"])

    app.dependency_overrides[current_user] = as_student
    first = client.post(
        "/student/practice/sessions",
        json={"tag_id": ids["child_id"], "count": 2, "feedback_mode": "IMMEDIATE"},
    )
    assert first.status_code == 201
    old_id = first.json()["id"]

    second = client.post(
        "/student/practice/sessions",
        json={"tag_id": ids["child_id"], "count": 1, "feedback_mode": "END"},
    )
    assert second.status_code == 201
    new_body = second.json()
    assert new_body["id"] != old_id
    assert new_body["status"] == "IN_PROGRESS"
    assert new_body["actual_count"] == 1

    with TestingSession() as db:
        old = db.get(PracticeSession, old_id)
        assert old is not None
        assert old.status == "FINISHED"
        assert old.finished_at is not None

    current = client.get("/student/practice/sessions/current").json()
    assert current["id"] == new_body["id"]

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_practice_end_mode_hides_until_finish():
    app, TestingSession, engine, ids = _setup()
    client = TestClient(app)

    def as_student():
        with TestingSession() as db:
            return db.get(User, ids["student_id"])

    app.dependency_overrides[current_user] = as_student
    created = client.post(
        "/student/practice/sessions",
        json={"count": 2, "feedback_mode": "END"},
    )
    assert created.status_code == 201
    session = created.json()
    session_id = session["id"]
    first = session["questions"][0]

    submitted = client.post(
        f"/student/practice/sessions/{session_id}/answers",
        json={"position": first["position"], "answer": "B"},
    ).json()
    assert submitted["revealed"] is False
    assert submitted["correct_answer"] is None
    assert submitted["is_correct"] is None

    # END mode allows rewriting before finish.
    rewritten = client.post(
        f"/student/practice/sessions/{session_id}/answers",
        json={"position": first["position"], "answer": "A"},
    ).json()
    assert rewritten["answer"] == "A"
    assert rewritten["revealed"] is False

    finished = client.post(f"/student/practice/sessions/{session_id}/finish").json()
    revealed = finished["questions"][0]
    assert revealed["correct_answer"] == "A"
    assert revealed["is_correct"] is True
    assert revealed["explanation"] is not None


def test_practice_programming_filter_and_auto_judge():
    app, TestingSession, engine, ids = _setup()
    client = TestClient(app)

    def as_student():
        with TestingSession() as db:
            return db.get(User, ids["student_id"])

    app.dependency_overrides[current_user] = as_student

    with TestingSession() as db:
        prog = Question(
            question_code="P3-PROG-1",
            type="PROGRAMMING",
            title="两数之和",
            content="从 stdin 读两个整数，输出它们的和",
            difficulty="EASY",
            answer=None,
            explanation="a+b",
            created_by=ids["admin_id"],
        )
        db.add(prog)
        db.flush()
        problem = ProgrammingProblem(
            question_id=prog.id,
            allowed_languages=["python", "c"],
            time_limit_ms=2000,
            memory_limit_kb=65536,
        )
        db.add(problem)
        db.flush()
        db.add(
            TestCase(
                programming_problem_id=problem.id,
                input_data="1 2\n",
                expected_output="3\n",
                is_public=True,
                score=10,
            )
        )
        db.add(QuestionTag(question_id=prog.id, tag_id=ids["child_id"]))
        db.commit()
        prog_id = prog.id

    preview = client.get(
        "/student/practice/preview",
        params={"question_type": "PROGRAMMING"},
    )
    assert preview.status_code == 200
    assert preview.json()["available_count"] >= 1

    created = client.post(
        "/student/practice/sessions",
        json={
            "count": 1,
            "question_type": "PROGRAMMING",
            "feedback_mode": "END",
        },
    )
    assert created.status_code == 201
    session = created.json()
    assert session["feedback_mode"] == "IMMEDIATE"
    assert session["question_type"] == "PROGRAMMING"
    assert session["questions"][0]["type"] == "PROGRAMMING"
    assert session["questions"][0]["programming"] is not None

    with patch(
        "app.programming_judge.judge_practice_programming",
        return_value=(
            True,
            {
                "engine": "judge0",
                "status": "DONE",
                "message": None,
                "language": "python",
                "passed": 1,
                "total": 1,
                "cases": [{"index": 1, "is_public": True, "passed": True, "status": "Accepted", "score": 10}],
            },
        ),
    ):
        submitted = client.post(
            f"/student/practice/sessions/{session['id']}/answers",
            json={
                "position": session["questions"][0]["position"],
                "answer": {"language": "python", "code": "print(sum(map(int, input().split())))"},
            },
        )
    assert submitted.status_code == 200
    body = submitted.json()
    assert body["revealed"] is True
    assert body["is_correct"] is True
    assert body["judge_detail"] is not None
    assert body["judge_detail"]["status"] == "DONE"

    with TestingSession() as db:
        assert db.get(Question, prog_id) is not None

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_soft_deleted_question_blocks_new_practice_answer_keeps_session_snapshot():
    """Bank soft-delete stops further answering; session still serves snapshot content."""
    app, TestingSession, engine, ids = _setup()
    client = TestClient(app)

    def as_student():
        with TestingSession() as db:
            return db.get(User, ids["student_id"])

    app.dependency_overrides[current_user] = as_student

    created = client.post(
        "/student/practice/sessions",
        json={"count": 1, "feedback_mode": "IMMEDIATE", "tag_id": ids["child_id"]},
    )
    assert created.status_code == 201, created.text
    session = created.json()
    session_id = session["id"]
    position = session["questions"][0]["position"]
    question_id = session["questions"][0]["question_id"]
    assert session["questions"][0]["content"]

    with TestingSession() as db:
        q = db.get(Question, question_id)
        assert q is not None
        q.deleted_at = datetime.now(timezone.utc)
        db.commit()

    blocked = client.post(
        f"/student/practice/sessions/{session_id}/answers",
        json={"position": position, "answer": "A"},
    )
    assert blocked.status_code == 409
    assert "no longer be answered" in blocked.json()["detail"]

    detail = client.get(f"/student/practice/sessions/{session_id}")
    assert detail.status_code == 200
    assert detail.json()["questions"][0]["content"]

    solo = client.get(f"/student/practice/questions/{question_id}")
    assert solo.status_code == 404

    Base.metadata.drop_all(engine)
    engine.dispose()

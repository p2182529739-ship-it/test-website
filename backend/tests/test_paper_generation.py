from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.exam_models import Exam, ExamQuestion, PaperGeneration, PaperTemplate
from app.models import User
from app.org_models import Organization
from app.paper_generation import allocate_ratio_counts, DifficultyRatio, expand_rules, GenerationRule, router
from app.question_models import Question, QuestionTag, Tag
from app.security import current_user


def _client_with_bank():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        db.add(Organization(id=1, name="默认组织"))
        admin = User(
            username="admin",
            email="admin@example.com",
            password_hash="test",
            role="admin",
            org_id=1,
        )
        db.add(admin)
        db.flush()
        exam = Exam(title="Draft", duration_minutes=60, status="DRAFT", created_by=admin.id, org_id=1)
        tag = Tag(name="Linux", full_path="Linux", depth=0)
        db.add_all([exam, tag])
        db.flush()
        for index, difficulty in enumerate(["EASY", "EASY", "MEDIUM", "MEDIUM", "HARD", "HARD"]):
            question = Question(
                question_code=f"Q-{index}",
                type="SINGLE_CHOICE",
                title=f"Question {index}",
                content=f"Question {index}",
                difficulty=difficulty,
                answer="A",
                created_by=admin.id,
            )
            db.add(question)
            db.flush()
            db.add(QuestionTag(question_id=question.id, tag_id=tag.id))
        exam_id, admin_id, tag_id = exam.id, admin.id, tag.id
        db.commit()

    app = FastAPI()
    app.include_router(router)

    def override_db():
        with TestingSession() as db:
            yield db

    def override_user():
        with TestingSession() as db:
            return db.get(User, admin_id)

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = override_user
    from app.security import require_admin

    app.dependency_overrides[require_admin] = override_user
    return TestClient(app), TestingSession, engine, exam_id, tag_id


def test_allocate_ratio_counts_sum_to_total():
    counts = allocate_ratio_counts(10, DifficultyRatio(easy=30, medium=50, hard=20))
    assert counts == {"EASY": 3, "MEDIUM": 5, "HARD": 2}
    assert sum(counts.values()) == 10


def test_expand_rules_applies_global_ratio():
    rules = expand_rules(
        [GenerationRule(type="SINGLE_CHOICE", count=10, score=2)],
        DifficultyRatio(easy=30, medium=50, hard=20),
    )
    assert [(rule.difficulty, rule.count, rule.score) for rule in rules] == [
        ("EASY", 3, 2),
        ("MEDIUM", 5, 2),
        ("HARD", 2, 2),
    ]


def test_generate_paper_rejects_shortage_and_records_reproducible_seed():
    client, TestingSession, engine, exam_id, tag_id = _client_with_bank()

    shortage = client.post(
        f"/exams/{exam_id}/generate",
        json={
            "rules": [{"type": "SINGLE_CHOICE", "difficulty": "EASY", "count": 5, "score": 2}],
            "tag_ids": [tag_id],
            "tag_match": "all",
            "seed": 123,
        },
    )
    assert shortage.status_code == 409
    with TestingSession() as db:
        assert db.scalar(select(func.count()).select_from(ExamQuestion)) == 0
        assert db.scalar(select(func.count()).select_from(PaperGeneration)) == 0

    request = {
        "rules": [{"type": "SINGLE_CHOICE", "difficulty": "EASY", "count": 2, "score": 3}],
        "tag_ids": [tag_id],
        "tag_match": "all",
        "seed": 123,
    }
    first = client.post(f"/exams/{exam_id}/generate", json=request)
    assert first.status_code == 200
    result = first.json()
    assert result["generated_count"] == 2
    assert result["total_score"] == 6
    assert result["preview"] is False
    with TestingSession() as db:
        record = db.scalar(select(PaperGeneration).where(PaperGeneration.preview_only.is_(False)))
        assert record.seed == 123
        assert record.generated_question_ids == result["question_ids"]
        assert db.scalar(select(func.count()).select_from(ExamQuestion)) == 2

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_preview_does_not_write_exam_questions_and_templates_work():
    client, TestingSession, engine, exam_id, tag_id = _client_with_bank()

    created = client.post(
        "/paper-templates",
        json={
            "name": "Linux 进阶",
            "description": "demo",
            "rules": [{"type": "SINGLE_CHOICE", "count": 4, "score": 2}],
            "tag_ids": [tag_id],
            "tag_match": "any",
            "difficulty_ratio": {"easy": 50, "medium": 25, "hard": 25},
            "is_default": True,
        },
    )
    assert created.status_code == 201
    template_id = created.json()["id"]

    preview = client.post(
        f"/exams/{exam_id}/generate",
        json={"template_id": template_id, "preview": True, "seed": 7},
    )
    assert preview.status_code == 200
    body = preview.json()
    assert body["preview"] is True
    assert body["generated_count"] == 4
    assert len(body["items"]) == 4
    with TestingSession() as db:
        assert db.scalar(select(func.count()).select_from(ExamQuestion)) == 0
        assert db.scalar(select(func.count()).select_from(PaperGeneration).where(PaperGeneration.preview_only.is_(True))) == 1

    confirm = client.post(
        f"/exams/{exam_id}/generate",
        json={"template_id": template_id, "preview": False, "seed": 7},
    )
    assert confirm.status_code == 200
    assert confirm.json()["question_ids"] == body["question_ids"]
    with TestingSession() as db:
        assert db.scalar(select(func.count()).select_from(ExamQuestion)) == 4

    history = client.get(f"/exams/{exam_id}/generations")
    assert history.status_code == 200
    assert len(history.json()) >= 2

    copied = client.post(f"/paper-templates/{template_id}/copy")
    assert copied.status_code == 201
    assert "副本" in copied.json()["name"]
    assert copied.json()["is_default"] is False

    templates = client.get("/paper-templates")
    assert templates.status_code == 200
    assert len(templates.json()) == 2

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_auto_seed_fits_postgres_integer_and_rejects_overflow():
    """Regression: secrets.randbits(63) overflowed INTEGER and returned 500."""
    client, TestingSession, engine, exam_id, tag_id = _client_with_bank()

    overflow = client.post(
        f"/exams/{exam_id}/generate",
        json={
            "rules": [{"type": "SINGLE_CHOICE", "difficulty": "EASY", "count": 1, "score": 2}],
            "tag_ids": [tag_id],
            "preview": True,
            "seed": 2**63 - 1,
        },
    )
    assert overflow.status_code == 422

    preview = client.post(
        f"/exams/{exam_id}/generate",
        json={
            "rules": [{"type": "SINGLE_CHOICE", "difficulty": "EASY", "count": 1, "score": 2}],
            "tag_ids": [tag_id],
            "preview": True,
        },
    )
    assert preview.status_code == 200, preview.text
    seed = preview.json()["seed"]
    assert 0 <= seed <= 2_147_483_647

    with TestingSession() as db:
        record = db.scalar(select(PaperGeneration).where(PaperGeneration.preview_only.is_(True)))
        assert record is not None
        assert record.seed == seed

    Base.metadata.drop_all(engine)
    engine.dispose()

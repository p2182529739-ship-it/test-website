from app.exam_models import ExamQuestion, ExamQuestionSnapshot
from app.exam_question_routes import build_item
from app.question_models import Question


def test_exam_question_response_uses_snapshot_and_hides_private_cases():
    question = Question(
        question_code="CURRENT", type="SINGLE_CHOICE", title="Current title",
        content="Current content", difficulty="HARD", answer="B", created_by=1,
    )
    link = ExamQuestion(id=9, exam_id=2, question_id=3, position=1, score=5)
    link._snapshot = ExamQuestionSnapshot(
        exam_question_id=9, question_code="SNAP", type="PROGRAMMING", title="Original title",
        content="Original content", difficulty="MEDIUM", answer=None, explanation="secret explanation",
        programming={
            "allowed_languages": ["python"], "time_limit_ms": 2000, "memory_limit_kb": 131072,
            "test_cases": [
                {"input_data": "1 2", "expected_output": "3", "is_public": True, "score": 1},
                {"input_data": "4 5", "expected_output": "9", "is_public": False, "score": 1},
            ],
        },
    )
    item = build_item(link, question)
    assert item["title"] == "Original title"
    assert item["question_code"] == "SNAP"
    assert len(item["programming"]["test_cases"]) == 1
    assert item["programming"]["test_cases"][0]["expected_output"] == "3"
    assert "answer" not in item and "explanation" not in item

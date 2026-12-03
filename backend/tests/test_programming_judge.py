"""Unit tests for Judge0 programming grading (mocked HTTP)."""

from unittest.mock import patch

from app.config import settings
from app.judge0_client import case_passed, normalize_output, resolve_language_id
from app.programming_judge import (
    judge_exam_programming,
    judge_programming,
    public_judge_detail,
)


def test_language_mapping():
    assert resolve_language_id("python3") == 71
    assert resolve_language_id("c") == 50
    assert resolve_language_id("C++") == 54
    assert resolve_language_id("cpp") == 54
    assert resolve_language_id("unknown-lang") is None


def test_normalize_output_strips_trailing_whitespace():
    assert normalize_output("a  \r\nb\n\n") == "a\nb"


def test_case_passed_accepts_status_3():
    assert case_passed({"status": {"id": 3, "description": "Accepted"}, "stdout": "1\n"}, "1")


def test_score_scale_and_partial_pass():
    cases = [
        {"index": 1, "input_data": "", "expected_output": "1", "is_public": True, "score": 5},
        {"index": 2, "input_data": "", "expected_output": "2", "is_public": False, "score": 5},
    ]

    def fake_submit(**kwargs):
        expected = kwargs["expected_output"]
        if expected == "1":
            return {"status": {"id": 3, "description": "Accepted"}, "stdout": "1", "time": "0.01", "memory": 1000}
        return {"status": {"id": 4, "description": "Wrong Answer"}, "stdout": "9", "time": "0.01", "memory": 1000}

    with patch.object(settings, "judge0_enabled", True), patch(
        "app.programming_judge.submit_and_wait", side_effect=fake_submit
    ):
        earned, correct, detail = judge_programming(
            submitted={"language": "python3", "code": "print(1)"},
            cases=cases,
            time_limit_ms=2000,
            memory_limit_kb=131072,
            paper_score=20,
        )

    assert earned == 10  # half of paper score
    assert correct is False
    assert detail["status"] == "DONE"
    assert detail["passed"] == 1
    assert detail["total"] == 2


def test_all_pass_full_score():
    cases = [
        {"index": 1, "input_data": "", "expected_output": "ok", "is_public": True, "score": 10},
    ]

    with patch.object(settings, "judge0_enabled", True), patch(
        "app.programming_judge.submit_and_wait",
        return_value={"status": {"id": 3, "description": "Accepted"}, "stdout": "ok", "time": "0.0", "memory": 1},
    ):
        earned, correct, detail = judge_exam_programming(
            submitted={"language": "python", "code": "print('ok')"},
            programming_snapshot={
                "allowed_languages": ["python"],
                "time_limit_ms": 1000,
                "memory_limit_kb": 65536,
                "test_cases": cases,
            },
            paper_score=15,
        )

    assert earned == 15
    assert correct is True
    assert detail["status"] == "DONE"


def test_disabled_judge_degrades():
    with patch.object(settings, "judge0_enabled", False):
        earned, correct, detail = judge_exam_programming(
            submitted={"language": "python3", "code": "print(1)"},
            programming_snapshot={
                "test_cases": [
                    {"input_data": "", "expected_output": "1", "is_public": True, "score": 1}
                ],
                "time_limit_ms": 1000,
                "memory_limit_kb": 65536,
            },
            paper_score=10,
        )
    assert earned is None
    assert correct is None
    assert detail["status"] == "SKIPPED"


def test_judge0_error_degrades():
    from app.judge0_client import Judge0Error

    with patch.object(settings, "judge0_enabled", True), patch(
        "app.programming_judge.submit_and_wait",
        side_effect=Judge0Error("down"),
    ):
        earned, correct, detail = judge_programming(
            submitted={"language": "python3", "code": "print(1)"},
            cases=[{"index": 1, "input_data": "", "expected_output": "1", "is_public": True, "score": 1}],
            time_limit_ms=1000,
            memory_limit_kb=65536,
            paper_score=10,
        )
    assert earned is None
    assert correct is None
    assert detail["status"] == "ERROR"


def test_public_judge_detail_hides_private_stdout():
    detail = {
        "engine": "judge0",
        "status": "DONE",
        "message": None,
        "language": "python3",
        "passed": 1,
        "total": 2,
        "cases": [
            {
                "index": 1,
                "is_public": True,
                "passed": True,
                "status": "Accepted",
                "stdout_preview": "1",
                "expected_output": "1",
                "score": 1,
            },
            {
                "index": 2,
                "is_public": False,
                "passed": False,
                "status": "Wrong Answer",
                "stdout_preview": "secret",
                "expected_output": "hidden",
                "score": 0,
            },
        ],
    }
    public = public_judge_detail(detail)
    assert public is not None
    assert public["cases"][0].get("stdout_preview") == "1"
    assert public["cases"][0].get("expected_output") == "1"
    assert "stdout_preview" not in public["cases"][1]
    assert "expected_output" not in public["cases"][1]

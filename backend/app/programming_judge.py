"""Grade programming submissions via Judge0 using snapshot or live test cases."""

from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .judge0_client import (
    Judge0Error,
    case_passed,
    resolve_language_id,
    submit_and_wait,
)
from .question_models import ProgrammingProblem, TestCase


def _parse_submission(submitted: Any) -> tuple[str | None, str | None]:
    if not isinstance(submitted, dict):
        return None, None
    language = submitted.get("language")
    code = submitted.get("code")
    if not isinstance(language, str) or not isinstance(code, str):
        return None, None
    if not code.strip():
        return language.strip(), None
    return language.strip(), code


def _cases_from_snapshot(programming: dict | None) -> tuple[list[dict], int, int]:
    if not programming or not isinstance(programming, dict):
        return [], 2000, 131072
    raw_cases = programming.get("test_cases") or []
    cases: list[dict] = []
    for index, case in enumerate(raw_cases, 1):
        if not isinstance(case, dict):
            continue
        cases.append(
            {
                "index": index,
                "input_data": case.get("input_data") or "",
                "expected_output": case.get("expected_output") or "",
                "is_public": bool(case.get("is_public")),
                "score": int(case.get("score") or 0),
            }
        )
    time_limit = int(programming.get("time_limit_ms") or 2000)
    memory_limit = int(programming.get("memory_limit_kb") or 131072)
    return cases, time_limit, memory_limit


def _cases_from_db(db: Session, question_id: int) -> tuple[list[dict], int, int]:
    problem = db.scalar(
        select(ProgrammingProblem).where(ProgrammingProblem.question_id == question_id)
    )
    if problem is None:
        return [], 2000, 131072
    rows = db.scalars(
        select(TestCase)
        .where(TestCase.programming_problem_id == problem.id)
        .order_by(TestCase.id)
    ).all()
    cases = [
        {
            "index": index,
            "input_data": row.input_data or "",
            "expected_output": row.expected_output or "",
            "is_public": bool(row.is_public),
            "score": int(row.score or 0),
        }
        for index, row in enumerate(rows, 1)
    ]
    return cases, int(problem.time_limit_ms), int(problem.memory_limit_kb)


def _scale_score(*, paper_score: int, earned_case_score: int, total_case_score: int) -> int:
    if paper_score <= 0:
        return 0
    if total_case_score <= 0:
        return paper_score if earned_case_score > 0 else 0
    return int(round(paper_score * (earned_case_score / total_case_score)))


def _public_detail(detail: dict) -> dict:
    """Strip hidden-case IO before returning to students."""
    cases = []
    for case in detail.get("cases") or []:
        item = {
            "index": case.get("index"),
            "is_public": case.get("is_public"),
            "passed": case.get("passed"),
            "status": case.get("status"),
            "time": case.get("time"),
            "memory": case.get("memory"),
            "score": case.get("score"),
        }
        if case.get("is_public"):
            item["stdout_preview"] = case.get("stdout_preview")
            # Public samples may expose expected output for student-side diff UI.
            if case.get("expected_output") is not None:
                item["expected_output"] = case.get("expected_output")
        cases.append(item)
    return {
        "engine": detail.get("engine"),
        "status": detail.get("status"),
        "message": detail.get("message"),
        "language": detail.get("language"),
        "passed": detail.get("passed"),
        "total": detail.get("total"),
        "cases": cases,
    }


def public_judge_detail(detail: dict | list | None) -> dict | None:
    if not isinstance(detail, dict):
        return None
    return _public_detail(detail)


def judge_programming(
    *,
    submitted: Any,
    cases: list[dict],
    time_limit_ms: int,
    memory_limit_kb: int,
    paper_score: int,
) -> tuple[int | None, bool | None, dict]:
    """Return (earned_score, is_correct, judge_detail)."""
    language, code = _parse_submission(submitted)
    if code is None:
        return None, None, {
            "engine": "judge0",
            "status": "SKIPPED",
            "message": "未提交有效代码",
            "language": language,
            "passed": 0,
            "total": 0,
            "cases": [],
        }

    if not settings.judge0_enabled:
        return None, None, {
            "engine": "judge0",
            "status": "SKIPPED",
            "message": "自动评测未启用",
            "language": language,
            "passed": 0,
            "total": len(cases),
            "cases": [],
        }

    language_id = resolve_language_id(language)
    if language_id is None:
        return None, None, {
            "engine": "judge0",
            "status": "SKIPPED",
            "message": f"不支持的语言：{language}",
            "language": language,
            "passed": 0,
            "total": len(cases),
            "cases": [],
        }

    if not cases:
        return None, None, {
            "engine": "judge0",
            "status": "SKIPPED",
            "message": "题目未配置测试用例",
            "language": language,
            "passed": 0,
            "total": 0,
            "cases": [],
        }

    limited = cases[: settings.judge0_max_cases]
    case_results: list[dict] = []
    earned_case = 0
    total_case = sum(int(case.get("score") or 0) for case in limited)
    passed_count = 0

    try:
        for case in limited:
            result = submit_and_wait(
                source_code=code,
                language_id=language_id,
                stdin=str(case.get("input_data") or ""),
                expected_output=str(case.get("expected_output") or ""),
                time_limit_ms=time_limit_ms,
                memory_limit_kb=memory_limit_kb,
            )
            status = result.get("status") if isinstance(result.get("status"), dict) else {}
            status_desc = status.get("description") or "Unknown"
            ok = case_passed(result, str(case.get("expected_output") or ""))
            score = int(case.get("score") or 0) if ok else 0
            if ok:
                passed_count += 1
                earned_case += score
            stdout = result.get("stdout")
            preview = None
            expected_preview = None
            if case.get("is_public"):
                if isinstance(stdout, str):
                    preview = stdout[:500]
                expected = str(case.get("expected_output") or "")
                expected_preview = expected[:500]
            case_results.append(
                {
                    "index": case.get("index"),
                    "is_public": bool(case.get("is_public")),
                    "passed": ok,
                    "status": status_desc,
                    "time": result.get("time"),
                    "memory": result.get("memory"),
                    "score": score,
                    "stdout_preview": preview,
                    "expected_output": expected_preview,
                }
            )
    except Judge0Error as exc:
        return None, None, {
            "engine": "judge0",
            "status": "ERROR",
            "message": str(exc),
            "language": language,
            "passed": passed_count,
            "total": len(limited),
            "cases": case_results,
        }

    earned = _scale_score(
        paper_score=paper_score,
        earned_case_score=earned_case,
        total_case_score=total_case,
    )
    is_correct = earned == paper_score and paper_score > 0 and passed_count == len(limited)
    detail = {
        "engine": "judge0",
        "status": "DONE",
        "message": None,
        "language": language,
        "passed": passed_count,
        "total": len(limited),
        "cases": case_results,
    }
    return earned, is_correct, detail


def judge_exam_programming(
    *,
    submitted: Any,
    programming_snapshot: dict | None,
    paper_score: int,
) -> tuple[int | None, bool | None, dict]:
    cases, time_limit, memory_limit = _cases_from_snapshot(programming_snapshot)
    return judge_programming(
        submitted=submitted,
        cases=cases,
        time_limit_ms=time_limit,
        memory_limit_kb=memory_limit,
        paper_score=paper_score,
    )


def judge_exam_programming_public_only(
    *,
    submitted: Any,
    programming_snapshot: dict | None,
) -> tuple[bool | None, dict]:
    """Run only public sample cases from the published exam snapshot."""
    cases, time_limit, memory_limit = _cases_from_snapshot(programming_snapshot)
    public_cases = [case for case in cases if case.get("is_public")]
    if not public_cases:
        return None, {
            "engine": "judge0",
            "status": "SKIPPED",
            "message": "没有公开样例可运行",
            "language": None,
            "passed": 0,
            "total": 0,
            "cases": [],
        }
    for index, case in enumerate(public_cases, 1):
        case["index"] = index
    total = _normalize_case_scores(public_cases)
    _earned, is_correct, detail = judge_programming(
        submitted=submitted,
        cases=public_cases,
        time_limit_ms=time_limit,
        memory_limit_kb=memory_limit,
        paper_score=total,
    )
    if detail.get("status") != "DONE":
        return None, detail
    return is_correct, detail


def _normalize_case_scores(cases: list[dict]) -> int:
    total = sum(int(case.get("score") or 0) for case in cases) or len(cases) or 1
    if sum(int(case.get("score") or 0) for case in cases) == 0:
        for case in cases:
            case["score"] = 1
        total = len(cases) or 1
    return total


def judge_practice_programming(
    db: Session,
    *,
    question_id: int,
    submitted: Any,
) -> tuple[bool | None, dict]:
    cases, time_limit, memory_limit = _cases_from_db(db, question_id)
    total = _normalize_case_scores(cases)
    _earned, is_correct, detail = judge_programming(
        submitted=submitted,
        cases=cases,
        time_limit_ms=time_limit,
        memory_limit_kb=memory_limit,
        paper_score=total,
    )
    if detail.get("status") != "DONE":
        return None, detail
    return is_correct, detail


def judge_practice_programming_public_only(
    db: Session,
    *,
    question_id: int,
    submitted: Any,
) -> tuple[bool | None, dict]:
    """Run only public sample cases (for practice「运行」)."""
    cases, time_limit, memory_limit = _cases_from_db(db, question_id)
    public_cases = [case for case in cases if case.get("is_public")]
    if not public_cases:
        return None, {
            "engine": "judge0",
            "status": "SKIPPED",
            "message": "没有公开样例可运行",
            "language": None,
            "passed": 0,
            "total": 0,
            "cases": [],
        }
    # Re-index for display.
    for index, case in enumerate(public_cases, 1):
        case["index"] = index
    total = _normalize_case_scores(public_cases)
    _earned, is_correct, detail = judge_programming(
        submitted=submitted,
        cases=public_cases,
        time_limit_ms=time_limit,
        memory_limit_kb=memory_limit,
        paper_score=total,
    )
    if detail.get("status") != "DONE":
        return None, detail
    return is_correct, detail

"""End-to-end API test suite for the Test WebSite backend.

Runs against a live PostgreSQL database via the FastAPI TestClient.
Every test case records its outcome so a Markdown report can be generated.

Usage:
    cd backend
    ./.venv/bin/python scripts/run_api_tests.py
    ./.venv/bin/python scripts/run_api_tests.py --json-only
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import traceback
from dataclasses import dataclass, field, asdict
from datetime import datetime, timezone
from typing import Any, Callable

from fastapi.testclient import TestClient

import app.main
from app.db import Base, SessionLocal, engine
from app.models import User

ADMIN_USERNAME = "china"
ADMIN_PASSWORD = "zhoulongHUST123"
STUDENT_USERNAME = "test"
STUDENT_PASSWORD = "ZhouLong123456"


# --------------------------------------------------------------------------
# Test result bookkeeping
# --------------------------------------------------------------------------

@dataclass
class Case:
    id: str
    module: str
    name: str
    method: str
    path: str
    expected: str
    actual_status: int | None = None
    passed: bool = False
    detail: str = ""
    duration_ms: float = 0.0
    error: str = ""


@dataclass
class Module:
    name: str
    cases: list[Case] = field(default_factory=list)

    @property
    def passed(self) -> int:
        return sum(1 for c in self.cases if c.passed)

    @property
    def failed(self) -> int:
        return sum(1 for c in self.cases if not c.passed)


class Runner:
    def __init__(self) -> None:
        self.modules: list[Module] = []
        self._module: Module | None = None

    def module(self, name: str) -> Module:
        mod = Module(name=name)
        self.modules.append(mod)
        self._module = mod
        return mod

    def case(
        self,
        cid: str,
        name: str,
        method: str,
        path: str,
        expected: str,
    ) -> Case:
        case = Case(
            id=cid,
            module=self._module.name if self._module else "general",
            name=name,
            method=method,
            path=path,
            expected=expected,
        )
        assert self._module is not None
        self._module.cases.append(case)
        return case

    def record(
        self,
        case: Case,
        status: int | None,
        passed: bool,
        detail: str = "",
        error: str = "",
        elapsed: float = 0.0,
    ) -> None:
        case.actual_status = status
        case.passed = passed
        case.detail = detail
        case.error = error
        case.duration_ms = round(elapsed, 1)

    @property
    def all_cases(self) -> list[Case]:
        return [c for m in self.modules for c in m.cases]

    @property
    def total_passed(self) -> int:
        return sum(m.passed for m in self.modules)

    @property
    def total_failed(self) -> int:
        return sum(m.failed for m in self.modules)


R = Runner()
client = TestClient(app.main.app)


def call(
    case: Case,
    method: str,
    path: str,
    *,
    expected: int | set[int] | list[int],
    token: str | None = None,
    json_body: Any = None,
    params: dict | None = None,
    check: Callable[[Any], bool] | None = None,
    describe: Callable[[Any], str] | None = None,
) -> Any:
    """Perform a request and evaluate the case outcome."""
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    start = time.perf_counter()
    try:
        resp = client.request(
            method,
            path,
            headers=headers,
            json=json_body,
            params=params,
        )
    except Exception as exc:  # noqa: BLE001
        elapsed = (time.perf_counter() - start) * 1000
        R.record(
            case,
            None,
            False,
            detail="",
            error=f"{type(exc).__name__}: {exc}",
            elapsed=elapsed,
        )
        return None

    elapsed = (time.perf_counter() - start) * 1000
    expected_set = {expected} if isinstance(expected, int) else set(expected)
    status_ok = resp.status_code in expected_set

    body: Any
    try:
        body = resp.json()
    except Exception:  # noqa: BLE001
        body = resp.text

    extra_ok = True
    detail = ""
    if check is not None:
        try:
            extra_ok = check(body)
        except Exception as exc:  # noqa: BLE001
            extra_ok = False
            detail = f"check raised {type(exc).__name__}: {exc}"
        if extra_ok and not detail:
            detail = describe(body) if describe else ""
    elif describe:
        detail = describe(body)

    passed = status_ok and extra_ok
    if not status_ok:
        detail = f"expected {sorted(expected_set)}, got {resp.status_code}: {str(body)[:200]}"
    elif not extra_ok and not detail:
        detail = f"response check failed: {str(body)[:200]}"

    R.record(case, resp.status_code, passed, detail=detail, elapsed=elapsed)
    return body


# --------------------------------------------------------------------------
# Setup / teardown
# --------------------------------------------------------------------------

def reset_data() -> None:
    """Wipe transactional data and recreate the two test accounts."""
    from app.attempt_models import AttemptAnswer, ExamAttempt
    from app.exam_models import Exam, ExamQuestion
    from app.question_models import (
        ProgrammingProblem,
        Question,
        QuestionTag,
        Tag,
        TestCase,
    )

    with SessionLocal() as db:
        db.query(AttemptAnswer).delete()
        db.query(ExamAttempt).delete()
        db.query(ExamQuestion).delete()
        db.query(Exam).delete()
        db.query(TestCase).delete()
        db.query(ProgrammingProblem).delete()
        db.query(QuestionTag).delete()
        db.query(Question).delete()
        db.query(Tag).delete()
        db.query(User).delete()
        db.commit()

    from app.security import hash_password

    with SessionLocal() as db:
        db.add_all(
            [
                User(
                    username=ADMIN_USERNAME,
                    email="china@example.com",
                    password_hash=hash_password(ADMIN_PASSWORD),
                    role="admin",
                ),
                User(
                    username=STUDENT_USERNAME,
                    email="test@example.com",
                    password_hash=hash_password(STUDENT_PASSWORD),
                    role="student",
                ),
            ]
        )
        db.commit()


def login(username: str, password: str) -> str | None:
    resp = client.post(
        "/api/auth/login", json={"username": username, "password": password}
    )
    if resp.status_code != 200:
        return None
    return resp.json()["access_token"]


# --------------------------------------------------------------------------
# Test modules
# --------------------------------------------------------------------------

def test_health() -> None:
    m = R.module("01 健康检查 / Health")
    c = R.case("HC-01", "健康检查返回 ok", "GET", "/health", "200")
    call(
        c,
        "GET",
        "/health",
        expected=200,
        check=lambda b: b.get("status") == "ok",
        describe=lambda b: f"status={b.get('status')}",
    )

    c = R.case("HC-02", "OpenAPI 文档可访问", "GET", "/openapi.json", "200")
    body = call(
        c,
        "GET",
        "/openapi.json",
        expected=200,
        check=lambda b: "paths" in b,
        describe=lambda b: f"{len(b.get('paths', {}))} paths",
    )
    c.detail = c.detail or f"{len(body.get('paths', {}))} paths"


def test_auth() -> tuple[str, str]:
    m = R.module("02 认证与授权 / Auth & RBAC")
    admin = student = ""

    c = R.case("AU-01", "管理员登录成功", "POST", "/api/auth/login", "200 + access_token")
    body = call(
        c,
        "POST",
        "/api/auth/login",
        expected=200,
        json_body={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD},
        check=lambda b: bool(b.get("access_token")) and b.get("token_type") == "bearer",
        describe=lambda b: "token issued",
    )
    admin = body.get("access_token") if body else ""

    c = R.case("AU-02", "学生登录成功", "POST", "/api/auth/login", "200 + access_token")
    body = call(
        c,
        "POST",
        "/api/auth/login",
        expected=200,
        json_body={"username": STUDENT_USERNAME, "password": STUDENT_PASSWORD},
        check=lambda b: bool(b.get("access_token")),
        describe=lambda b: "token issued",
    )
    student = body.get("access_token") if body else ""

    c = R.case("AU-03", "错误密码被拒绝", "POST", "/api/auth/login", "401")
    call(
        c,
        "POST",
        "/api/auth/login",
        expected=401,
        json_body={"username": ADMIN_USERNAME, "password": "wrong-password"},
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("AU-04", "不存在的用户被拒绝", "POST", "/api/auth/login", "401")
    call(
        c,
        "POST",
        "/api/auth/login",
        expected=401,
        json_body={"username": "no-such-user", "password": "whatever"},
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("AU-05", "注册新学生账号", "POST", "/api/auth/register", "201 + role=student")
    call(
        c,
        "POST",
        "/api/auth/register",
        expected=201,
        json_body={
            "username": "reg_user",
            "email": "reg_user@example.com",
            "password": "RegUserPass123",
        },
        check=lambda b: b.get("role") == "student" and "password" not in b and "password_hash" not in b,
        describe=lambda b: f"id={b.get('id')} role={b.get('role')} (no password leaked)",
    )

    c = R.case("AU-06", "重复用户名注册被拒绝", "POST", "/api/auth/register", "409")
    call(
        c,
        "POST",
        "/api/auth/register",
        expected=409,
        json_body={
            "username": "reg_user",
            "email": "reg_user@example.com",
            "password": "RegUserPass123",
        },
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("AU-07", "重复邮箱注册被拒绝", "POST", "/api/auth/register", "409")
    call(
        c,
        "POST",
        "/api/auth/register",
        expected=409,
        json_body={
            "username": "reg_user2",
            "email": "reg_user@example.com",
            "password": "RegUserPass123",
        },
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("AU-08", "密码过短被拒绝", "POST", "/api/auth/register", "422")
    call(
        c,
        "POST",
        "/api/auth/register",
        expected=422,
        json_body={
            "username": "shortpw",
            "email": "shortpw@example.com",
            "password": "abc",
        },
        describe=lambda b: "validation error",
    )

    c = R.case("AU-09", "非法用户名被拒绝", "POST", "/api/auth/register", "422")
    call(
        c,
        "POST",
        "/api/auth/register",
        expected=422,
        json_body={
            "username": "bad name!",
            "email": "bad@example.com",
            "password": "GoodPass123",
        },
        describe=lambda b: "validation error",
    )

    c = R.case("AU-10", "获取当前用户信息（管理员）", "GET", "/api/users/me", "200")
    call(
        c,
        "GET",
        "/api/users/me",
        expected=200,
        token=admin,
        check=lambda b: b.get("username") == ADMIN_USERNAME and b.get("role") == "admin",
        describe=lambda b: f"username={b.get('username')} role={b.get('role')}",
    )

    c = R.case("AU-11", "获取当前用户信息（学生）", "GET", "/api/users/me", "200")
    call(
        c,
        "GET",
        "/api/users/me",
        expected=200,
        token=student,
        check=lambda b: b.get("username") == STUDENT_USERNAME and b.get("role") == "student",
        describe=lambda b: f"username={b.get('username')} role={b.get('role')}",
    )

    c = R.case("AU-12", "无 token 访问受保护接口", "GET", "/api/users/me", "401")
    call(c, "GET", "/api/users/me", expected=401, describe=lambda b: str(b.get("detail")))

    c = R.case("AU-13", "伪造 token 被拒绝", "GET", "/api/users/me", "401")
    call(
        c,
        "GET",
        "/api/users/me",
        expected=401,
        token="not.a.real.token",
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("AU-14", "管理员访问管理端概览", "GET", "/api/admin/overview", "200")
    call(
        c,
        "GET",
        "/api/admin/overview",
        expected=200,
        token=admin,
        check=lambda b: b.get("username") == ADMIN_USERNAME,
        describe=lambda b: str(b),
    )

    c = R.case("AU-15", "学生访问管理端被拒绝", "GET", "/api/admin/overview", "403")
    call(
        c,
        "GET",
        "/api/admin/overview",
        expected=403,
        token=student,
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("AU-16", "密码哈希存储校验（无明文）", "DB", "users table", "argon2id hash")
    from sqlalchemy import select as sa_select

    with SessionLocal() as db:
        rows = db.execute(sa_select(User)).scalars().all()
        hashes = [u.password_hash for u in rows]
        plaintext_hits = [
            u.username
            for u in rows
            if u.password_hash in (ADMIN_PASSWORD, STUDENT_PASSWORD)
        ]
        all_argon = all(h.startswith("$argon2id$") for h in hashes) if hashes else False
    c.actual_status = 200
    c.passed = all_argon and not plaintext_hits and len(hashes) >= 2
    c.detail = (
        f"{len(hashes)} users, all argon2id={all_argon}, plaintext rows={plaintext_hits or 'none'}"
    )

    return admin, student


def test_tags(admin: str, student: str) -> dict[str, int]:
    m = R.module("03 标签管理 / Tags")
    ids: dict[str, int] = {}

    c = R.case("TG-01", "管理员创建标签", "POST", "/api/tags", "201")
    body = call(
        c,
        "POST",
        "/api/tags",
        expected=201,
        token=admin,
        json_body={"name": "Python", "category": "语言"},
        check=lambda b: b.get("name") == "Python",
        describe=lambda b: f"id={b.get('id')} name={b.get('name')}",
    )
    ids["python"] = body.get("id") if body else 0

    c = R.case("TG-02", "创建第二个标签", "POST", "/api/tags", "201")
    body = call(
        c,
        "POST",
        "/api/tags",
        expected=201,
        token=admin,
        json_body={"name": "算法", "category": "计算机"},
        describe=lambda b: f"id={b.get('id')} name={b.get('name')}",
    )
    ids["algo"] = body.get("id") if body else 0

    c = R.case("TG-03", "重复标签名被拒绝", "POST", "/api/tags", "409")
    call(
        c,
        "POST",
        "/api/tags",
        expected=409,
        token=admin,
        json_body={"name": "Python", "category": "语言"},
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("TG-04", "空白标签名被拒绝", "POST", "/api/tags", "422")
    call(
        c,
        "POST",
        "/api/tags",
        expected=422,
        token=admin,
        json_body={"name": "   "},
        describe=lambda b: "validation error",
    )

    c = R.case("TG-05", "学生无权创建标签", "POST", "/api/tags", "403")
    call(
        c,
        "POST",
        "/api/tags",
        expected=403,
        token=student,
        json_body={"name": "student_tag"},
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("TG-06", "登录用户可列出标签", "GET", "/api/tags", "200")
    call(
        c,
        "GET",
        "/api/tags",
        expected=200,
        token=student,
        check=lambda b: isinstance(b, list) and len(b) >= 2,
        describe=lambda b: f"{len(b)} tags",
    )

    c = R.case("TG-07", "未登录不可列出标签", "GET", "/api/tags", "401")
    call(c, "GET", "/api/tags", expected=401, describe=lambda b: str(b.get("detail")))

    c = R.case("TG-08", "管理员更新标签", "PUT", "/api/tags/{id}", "200")
    call(
        c,
        "PUT",
        f"/api/tags/{ids['python']}",
        expected=200,
        token=admin,
        json_body={"name": "Python3", "category": "编程语言"},
        check=lambda b: b.get("name") == "Python3",
        describe=lambda b: f"name={b.get('name')} category={b.get('category')}",
    )

    c = R.case("TG-09", "更新不存在的标签", "PUT", "/api/tags/999999", "404")
    call(
        c,
        "PUT",
        "/api/tags/999999",
        expected=404,
        token=admin,
        json_body={"name": "nope"},
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("TG-10", "学生无权更新标签", "PUT", "/api/tags/{id}", "403")
    call(
        c,
        "PUT",
        f"/api/tags/{ids['algo']}",
        expected=403,
        token=student,
        json_body={"name": "hacked"},
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("TG-11", "管理员删除标签", "DELETE", "/api/tags/{id}", "204")
    call(
        c,
        "DELETE",
        f"/api/tags/{ids['algo']}",
        expected=204,
        token=admin,
        describe=lambda b: "deleted",
    )

    c = R.case("TG-12", "删除不存在的标签", "DELETE", "/api/tags/999999", "404")
    call(
        c,
        "DELETE",
        "/api/tags/999999",
        expected=404,
        token=admin,
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("TG-13", "学生无权删除标签", "DELETE", "/api/tags/{id}", "403")
    call(
        c,
        "DELETE",
        f"/api/tags/{ids['python']}",
        expected=403,
        token=student,
        describe=lambda b: str(b.get("detail")),
    )

    return ids


def test_questions(admin: str, student: str, tag_ids: dict[str, int]) -> dict[str, int]:
    m = R.module("04 题库管理 / Question Bank")
    qids: dict[str, int] = {}
    pid = tag_ids.get("python", 0)

    c = R.case("QB-01", "管理员创建单选题", "POST", "/api/questions", "201")
    body = call(
        c,
        "POST",
        "/api/questions",
        expected=201,
        token=admin,
        json_body={
            "question_code": "PY-001",
            "type": "SINGLE_CHOICE",
            "title": "哪个关键字声明常量？",
            "content": "哪个关键字声明常量？\nA. var\nB. const\nC. let\nD. function",
            "difficulty": "EASY",
            "answer": "B",
            "explanation": "const 用于声明块级常量。",
            "tag_ids": [pid] if pid else [],
        },
        check=lambda b: b.get("answer") == "B" and b.get("created_by") is not None,
        describe=lambda b: f"id={b.get('id')} code={b.get('question_code')}",
    )
    qids["single"] = body.get("id") if body else 0

    c = R.case("QB-02", "管理员创建多选题", "POST", "/api/questions", "201")
    body = call(
        c,
        "POST",
        "/api/questions",
        expected=201,
        token=admin,
        json_body={
            "question_code": "PY-002",
            "type": "MULTIPLE_CHOICE",
            "title": "以下哪些是可变的？",
            "content": "以下哪些是可变的？\nA. list\nB. tuple\nC. dict\nD. set",
            "difficulty": "MEDIUM",
            "answer": ["A", "C", "D"],
            "explanation": "tuple 不可变。",
            "tag_ids": [pid] if pid else [],
        },
        describe=lambda b: f"id={b.get('id')} code={b.get('question_code')}",
    )
    qids["multi"] = body.get("id") if body else 0

    c = R.case("QB-03", "管理员创建判断题", "POST", "/api/questions", "201")
    body = call(
        c,
        "POST",
        "/api/questions",
        expected=201,
        token=admin,
        json_body={
            "question_code": "TF-003",
            "type": "TRUE_FALSE",
            "title": "HTTP 是无状态协议。",
            "content": "HTTP 是无状态协议。",
            "difficulty": "EASY",
            "answer": True,
            "explanation": "HTTP 本身无状态。",
            "tag_ids": [],
        },
        describe=lambda b: f"id={b.get('id')} code={b.get('question_code')}",
    )
    qids["truefalse"] = body.get("id") if body else 0

    c = R.case("QB-04", "管理员创建填空题（多答案）", "POST", "/api/questions", "201")
    body = call(
        c,
        "POST",
        "/api/questions",
        expected=201,
        token=admin,
        json_body={
            "question_code": "FB-004",
            "type": "FILL_BLANK",
            "title": "Python 中表示字典的类型是 ____。",
            "content": "Python 中表示字典的类型是 ____。",
            "difficulty": "EASY",
            "answer": ["dict", "字典"],
            "explanation": "dict 是内置字典类型。",
            "tag_ids": [],
        },
        describe=lambda b: f"id={b.get('id')} code={b.get('question_code')}",
    )
    qids["fill"] = body.get("id") if body else 0

    c = R.case("QB-05", "管理员创建编程题（含隐藏用例）", "POST", "/api/questions", "201")
    body = call(
        c,
        "POST",
        "/api/questions",
        expected=201,
        token=admin,
        json_body={
            "question_code": "PG-005",
            "type": "PROGRAMMING",
            "title": "两数之和",
            "content": "给定 a、b，返回两数之和。",
            "difficulty": "HARD",
            "answer": None,
            "explanation": "直接相加即可。",
            "tag_ids": [],
            "programming": {
                "allowed_languages": ["python", "javascript"],
                "time_limit_ms": 2000,
                "memory_limit_kb": 131072,
                "test_cases": [
                    {
                        "input_data": "1 2",
                        "expected_output": "3",
                        "is_public": True,
                        "score": 10,
                    },
                    {
                        "input_data": "10 20",
                        "expected_output": "30",
                        "is_public": False,
                        "score": 20,
                    },
                ],
            },
        },
        check=lambda b: b.get("programming") is not None
        and len(b["programming"]["test_cases"]) == 2,
        describe=lambda b: f"id={b.get('id')} cases={len((b.get('programming') or {}).get('test_cases', []))}",
    )
    qids["prog"] = body.get("id") if body else 0

    c = R.case("QB-06", "单选题缺少答案被拒绝", "POST", "/api/questions", "422")
    call(
        c,
        "POST",
        "/api/questions",
        expected=422,
        token=admin,
        json_body={
            "question_code": "BAD-001",
            "type": "SINGLE_CHOICE",
            "title": "无答案",
            "content": "无答案",
            "difficulty": "EASY",
            "answer": None,
            "tag_ids": [],
        },
        describe=lambda b: "validation error",
    )

    c = R.case("QB-07", "判断题答案类型错误被拒绝", "POST", "/api/questions", "422")
    call(
        c,
        "POST",
        "/api/questions",
        expected=422,
        token=admin,
        json_body={
            "question_code": "BAD-002",
            "type": "TRUE_FALSE",
            "title": "错误类型",
            "content": "错误类型",
            "difficulty": "EASY",
            "answer": "yes",
            "tag_ids": [],
        },
        describe=lambda b: "validation error",
    )

    c = R.case("QB-08", "编程题缺少编程配置被拒绝", "POST", "/api/questions", "422")
    call(
        c,
        "POST",
        "/api/questions",
        expected=422,
        token=admin,
        json_body={
            "question_code": "BAD-003",
            "type": "PROGRAMMING",
            "title": "缺配置",
            "content": "缺配置",
            "difficulty": "EASY",
            "answer": None,
            "tag_ids": [],
        },
        describe=lambda b: "validation error",
    )

    c = R.case("QB-09", "非编程题携带编程配置被拒绝", "POST", "/api/questions", "422")
    call(
        c,
        "POST",
        "/api/questions",
        expected=422,
        token=admin,
        json_body={
            "question_code": "BAD-004",
            "type": "SINGLE_CHOICE",
            "title": "多余配置",
            "content": "多余配置",
            "difficulty": "EASY",
            "answer": "A",
            "tag_ids": [],
            "programming": {"allowed_languages": ["python"]},
        },
        describe=lambda b: "validation error",
    )

    c = R.case("QB-10", "重复题号被拒绝", "POST", "/api/questions", "409")
    call(
        c,
        "POST",
        "/api/questions",
        expected=409,
        token=admin,
        json_body={
            "question_code": "PY-001",
            "type": "SINGLE_CHOICE",
            "title": "重复题号",
            "content": "重复题号",
            "difficulty": "EASY",
            "answer": "A",
            "tag_ids": [],
        },
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("QB-11", "不存在的标签 ID 被拒绝", "POST", "/api/questions", "422")
    call(
        c,
        "POST",
        "/api/questions",
        expected=422,
        token=admin,
        json_body={
            "question_code": "BAD-005",
            "type": "SINGLE_CHOICE",
            "title": "坏标签",
            "content": "坏标签",
            "difficulty": "EASY",
            "answer": "A",
            "tag_ids": [999999],
        },
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("QB-12", "学生无权创建题目", "POST", "/api/questions", "403")
    call(
        c,
        "POST",
        "/api/questions",
        expected=403,
        token=student,
        json_body={
            "question_code": "STU-001",
            "type": "SINGLE_CHOICE",
            "title": "学生建题",
            "content": "学生建题",
            "difficulty": "EASY",
            "answer": "A",
            "tag_ids": [],
        },
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("QB-13", "未登录不可列出题目", "GET", "/api/questions", "401")
    call(c, "GET", "/api/questions", expected=401, describe=lambda b: str(b.get("detail")))

    c = R.case("QB-14", "学生查询题目列表（分页）", "GET", "/api/questions", "200 + 不含答案")
    call(
        c,
        "GET",
        "/api/questions",
        expected=200,
        token=student,
        params={"page": 1, "page_size": 20},
        check=lambda b: b.get("total", 0) >= 5
        and all("answer" not in it and "explanation" not in it for it in b.get("items", [])),
        describe=lambda b: f"total={b.get('total')} items={len(b.get('items', []))} (答案已隐藏)",
    )

    c = R.case("QB-15", "管理员查询题目列表（含答案）", "GET", "/api/questions", "200 + 含答案")
    call(
        c,
        "GET",
        "/api/questions",
        expected=200,
        token=admin,
        check=lambda b: b.get("total", 0) >= 5
        and all("answer" in it and "explanation" in it for it in b.get("items", [])),
        describe=lambda b: f"total={b.get('total')} (含答案与解析)",
    )

    c = R.case("QB-16", "按题型筛选", "GET", "/api/questions?type=", "200")
    call(
        c,
        "GET",
        "/api/questions",
        expected=200,
        token=student,
        params={"type": "SINGLE_CHOICE"},
        check=lambda b: all(i["type"] == "SINGLE_CHOICE" for i in b.get("items", [])),
        describe=lambda b: f"total={b.get('total')}",
    )

    c = R.case("QB-17", "按难度筛选", "GET", "/api/questions?difficulty=", "200")
    call(
        c,
        "GET",
        "/api/questions",
        expected=200,
        token=student,
        params={"difficulty": "HARD"},
        check=lambda b: all(i["difficulty"] == "HARD" for i in b.get("items", [])),
        describe=lambda b: f"total={b.get('total')}",
    )

    c = R.case("QB-18", "关键词搜索", "GET", "/api/questions?keyword=", "200")
    call(
        c,
        "GET",
        "/api/questions",
        expected=200,
        token=student,
        params={"keyword": "常量"},
        check=lambda b: b.get("total", 0) >= 1,
        describe=lambda b: f"total={b.get('total')}",
    )

    c = R.case("QB-19", "按标签筛选", "GET", "/api/questions?tag_id=", "200")
    call(
        c,
        "GET",
        "/api/questions",
        expected=200,
        token=student,
        params={"tag_id": pid},
        check=lambda b: b.get("total", 0) >= 1,
        describe=lambda b: f"total={b.get('total')}",
    )

    c = R.case("QB-20", "page_size 超过上限被拒绝", "GET", "/api/questions?page_size=101", "422")
    call(
        c,
        "GET",
        "/api/questions",
        expected=422,
        token=student,
        params={"page_size": 101},
        describe=lambda b: "validation error",
    )

    c = R.case("QB-21", "page 小于 1 被拒绝", "GET", "/api/questions?page=0", "422")
    call(
        c,
        "GET",
        "/api/questions",
        expected=422,
        token=student,
        params={"page": 0},
        describe=lambda b: "validation error",
    )

    c = R.case("QB-22", "题目详情（学生，无答案）", "GET", "/api/questions/{id}", "200")
    call(
        c,
        "GET",
        f"/api/questions/{qids['single']}",
        expected=200,
        token=student,
        check=lambda b: "answer" not in b and "explanation" not in b,
        describe=lambda b: f"id={b.get('id')} (答案已隐藏)",
    )

    c = R.case("QB-23", "题目详情（管理员，含答案）", "GET", "/api/questions/{id}", "200")
    call(
        c,
        "GET",
        f"/api/questions/{qids['single']}",
        expected=200,
        token=admin,
        check=lambda b: b.get("answer") == "B",
        describe=lambda b: f"answer={b.get('answer')}",
    )

    c = R.case("QB-24", "学生看到编程题隐藏用例被过滤", "GET", "/api/questions/{id}", "200 + 仅公开用例")
    call(
        c,
        "GET",
        f"/api/questions/{qids['prog']}",
        expected=200,
        token=student,
        check=lambda b: len(b["programming"]["test_cases"]) == 1
        and b["programming"]["test_cases"][0]["is_public"] is True,
        describe=lambda b: f"cases visible to student = {len(b['programming']['test_cases'])} (隐藏用例未泄漏)",
    )

    c = R.case("QB-25", "管理员看到全部编程用例", "GET", "/api/questions/{id}", "200 + 全部用例")
    call(
        c,
        "GET",
        f"/api/questions/{qids['prog']}",
        expected=200,
        token=admin,
        check=lambda b: len(b["programming"]["test_cases"]) == 2,
        describe=lambda b: f"cases visible to admin = {len(b['programming']['test_cases'])}",
    )

    c = R.case("QB-26", "不存在的题目返回 404", "GET", "/api/questions/999999", "404")
    call(
        c,
        "GET",
        "/api/questions/999999",
        expected=404,
        token=admin,
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("QB-27", "PATCH 局部更新（只改标题）", "PATCH", "/api/questions/{id}", "200 + 其余字段不变")
    call(
        c,
        "PATCH",
        f"/api/questions/{qids['single']}",
        expected=200,
        token=admin,
        json_body={"title": "哪个关键字声明常量？（已更新）"},
        check=lambda b: b.get("title") == "哪个关键字声明常量？（已更新）"
        and b.get("answer") == "B"
        and b.get("content") == "哪个关键字声明常量？\nA. var\nB. const\nC. let\nD. function"
        and b.get("difficulty") == "EASY",
        describe=lambda b: "标题已更新，答案/题干/难度保持不变",
    )

    c = R.case("QB-28", "PATCH 空 body 被拒绝", "PATCH", "/api/questions/{id}", "422")
    call(
        c,
        "PATCH",
        f"/api/questions/{qids['single']}",
        expected=422,
        token=admin,
        json_body={},
        describe=lambda b: "validation error",
    )

    c = R.case("QB-29", "PATCH 将答案置为 null 被拒绝", "PATCH", "/api/questions/{id}", "422")
    call(
        c,
        "PATCH",
        f"/api/questions/{qids['single']}",
        expected=422,
        token=admin,
        json_body={"answer": None},
        describe=lambda b: "validation error",
    )

    c = R.case("QB-30", "PATCH 未知字段被拒绝（extra=forbid）", "PATCH", "/api/questions/{id}", "422")
    call(
        c,
        "PATCH",
        f"/api/questions/{qids['single']}",
        expected=422,
        token=admin,
        json_body={"unknown_field": "x"},
        describe=lambda b: "validation error",
    )

    c = R.case("QB-31", "PATCH 编程题保留原测试用例", "PATCH", "/api/questions/{id}", "200 + 用例保留")
    call(
        c,
        "PATCH",
        f"/api/questions/{qids['prog']}",
        expected=200,
        token=admin,
        json_body={"difficulty": "MEDIUM"},
        check=lambda b: b.get("difficulty") == "MEDIUM"
        and len(b["programming"]["test_cases"]) == 2,
        describe=lambda b: f"difficulty={b.get('difficulty')} cases={len(b['programming']['test_cases'])} (未重建)",
    )

    c = R.case("QB-32", "学生无权 PATCH 题目", "PATCH", "/api/questions/{id}", "403")
    call(
        c,
        "PATCH",
        f"/api/questions/{qids['single']}",
        expected=403,
        token=student,
        json_body={"title": "hacked"},
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("QB-33", "PUT 全量替换题目", "PUT", "/api/questions/{id}", "200")
    call(
        c,
        "PUT",
        f"/api/questions/{qids['multi']}",
        expected=200,
        token=admin,
        json_body={
            "question_code": "PY-002",
            "type": "MULTIPLE_CHOICE",
            "title": "以下哪些是可变的？（已更新）",
            "content": "以下哪些是可变的？\nA. list\nB. tuple\nC. dict\nD. set",
            "difficulty": "HARD",
            "answer": ["A", "C"],
            "explanation": "已更新解析",
            "tag_ids": [],
        },
        check=lambda b: b.get("difficulty") == "HARD" and b.get("answer") == ["A", "C"],
        describe=lambda b: f"difficulty={b.get('difficulty')} answer={b.get('answer')}",
    )

    c = R.case("QB-34", "学生无权 PUT 题目", "PUT", "/api/questions/{id}", "403")
    call(
        c,
        "PUT",
        f"/api/questions/{qids['multi']}",
        expected=403,
        token=student,
        json_body={
            "question_code": "PY-002",
            "type": "MULTIPLE_CHOICE",
            "title": "hacked",
            "content": "hacked",
            "difficulty": "EASY",
            "answer": ["A"],
            "tag_ids": [],
        },
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("QB-35", "学生无权删除题目", "DELETE", "/api/questions/{id}", "403")
    call(
        c,
        "DELETE",
        f"/api/questions/{qids['fill']}",
        expected=403,
        token=student,
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("QB-36", "删除题目", "DELETE", "/api/questions/{id}", "204")
    call(
        c,
        "DELETE",
        f"/api/questions/{qids['fill']}",
        expected=204,
        token=admin,
        describe=lambda b: "deleted",
    )

    c = R.case("QB-37", "删除不存在的题目", "DELETE", "/api/questions/999999", "404")
    call(
        c,
        "DELETE",
        "/api/questions/999999",
        expected=404,
        token=admin,
        describe=lambda b: str(b.get("detail")),
    )

    return qids


def test_exams(admin: str, student: str, qids: dict[str, int]) -> dict[str, int]:
    m = R.module("05 考试与组卷 / Exams")
    eids: dict[str, int] = {}

    c = R.case("EX-01", "管理员创建考试（草稿）", "POST", "/api/exams", "201 + status=DRAFT")
    body = call(
        c,
        "POST",
        "/api/exams",
        expected=201,
        token=admin,
        json_body={
            "title": "综合测试卷",
            "description": "覆盖全部题型",
            "duration_minutes": 60,
        },
        check=lambda b: b.get("status") == "DRAFT" and b.get("duration_minutes") == 60,
        describe=lambda b: f"id={b.get('id')} status={b.get('status')}",
    )
    eids["main"] = body.get("id") if body else 0

    c = R.case("EX-02", "空白标题被拒绝", "POST", "/api/exams", "422")
    call(
        c,
        "POST",
        "/api/exams",
        expected=422,
        token=admin,
        json_body={"title": "   "},
        describe=lambda b: "validation error",
    )

    c = R.case("EX-03", "时长超范围被拒绝", "POST", "/api/exams", "422")
    call(
        c,
        "POST",
        "/api/exams",
        expected=422,
        token=admin,
        json_body={"title": "超时考试", "duration_minutes": 5000},
        describe=lambda b: "validation error",
    )

    c = R.case("EX-04", "学生无权创建考试", "POST", "/api/exams", "403")
    call(
        c,
        "POST",
        "/api/exams",
        expected=403,
        token=student,
        json_body={"title": "学生考试"},
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("EX-05", "组卷加入单选题", "POST", "/api/exams/{id}/questions", "201")
    call(
        c,
        "POST",
        f"/api/exams/{eids['main']}/questions",
        expected=201,
        token=admin,
        json_body={"question_id": qids["single"], "position": 1, "score": 10},
        check=lambda b: b.get("position") == 1 and b.get("score") == 10,
        describe=lambda b: f"question_id={b.get('question_id')} pos={b.get('position')} score={b.get('score')}",
    )

    c = R.case("EX-06", "组卷加入多选题", "POST", "/api/exams/{id}/questions", "201")
    call(
        c,
        "POST",
        f"/api/exams/{eids['main']}/questions",
        expected=201,
        token=admin,
        json_body={"question_id": qids["multi"], "position": 2, "score": 20},
        describe=lambda b: f"question_id={b.get('question_id')}",
    )

    c = R.case("EX-07", "组卷加入判断题", "POST", "/api/exams/{id}/questions", "201")
    call(
        c,
        "POST",
        f"/api/exams/{eids['main']}/questions",
        expected=201,
        token=admin,
        json_body={"question_id": qids["truefalse"], "position": 3, "score": 10},
        describe=lambda b: f"question_id={b.get('question_id')}",
    )

    c = R.case("EX-08", "组卷加入编程题", "POST", "/api/exams/{id}/questions", "201")
    call(
        c,
        "POST",
        f"/api/exams/{eids['main']}/questions",
        expected=201,
        token=admin,
        json_body={"question_id": qids["prog"], "position": 4, "score": 30},
        describe=lambda b: f"question_id={b.get('question_id')}",
    )

    c = R.case("EX-09", "重复加入同一题目被拒绝", "POST", "/api/exams/{id}/questions", "409")
    call(
        c,
        "POST",
        f"/api/exams/{eids['main']}/questions",
        expected=409,
        token=admin,
        json_body={"question_id": qids["single"], "position": 5, "score": 10},
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("EX-10", "位置冲突被拒绝", "POST", "/api/exams/{id}/questions", "409")
    call(
        c,
        "POST",
        f"/api/exams/{eids['main']}/questions",
        expected=409,
        token=admin,
        json_body={"question_id": qids["prog"], "position": 1, "score": 10},
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("EX-11", "加入不存在的题目返回 404", "POST", "/api/exams/{id}/questions", "404")
    call(
        c,
        "POST",
        f"/api/exams/{eids['main']}/questions",
        expected=404,
        token=admin,
        json_body={"question_id": 999999, "position": 9, "score": 10},
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("EX-12", "学生无权组卷", "POST", "/api/exams/{id}/questions", "403")
    call(
        c,
        "POST",
        f"/api/exams/{eids['main']}/questions",
        expected=403,
        token=student,
        json_body={"question_id": qids["single"], "position": 8, "score": 10},
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("EX-13", "查看组卷列表（管理员）", "GET", "/api/exams/{id}/questions", "200 + 4题/70分")
    call(
        c,
        "GET",
        f"/api/exams/{eids['main']}/questions",
        expected=200,
        token=admin,
        check=lambda b: b.get("total_questions") == 4 and b.get("total_score") == 70
        and all("answer" not in i for i in b.get("items", [])),
        describe=lambda b: f"{b.get('total_questions')} 题, {b.get('total_score')} 分 (答案未泄漏)",
    )

    c = R.case("EX-14", "调整题目分值", "PATCH", "/api/exams/{id}/questions/{qid}", "200")
    call(
        c,
        "PATCH",
        f"/api/exams/{eids['main']}/questions/{qids['single']}",
        expected=200,
        token=admin,
        json_body={"score": 15},
        check=lambda b: b.get("score") == 15,
        describe=lambda b: f"score={b.get('score')}",
    )

    c = R.case("EX-15", "调整到冲突位置被拒绝", "PATCH", "/api/exams/{id}/questions/{qid}", "409")
    call(
        c,
        "PATCH",
        f"/api/exams/{eids['main']}/questions/{qids['single']}",
        expected=409,
        token=admin,
        json_body={"position": 2},
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("EX-16", "移除题目", "DELETE", "/api/exams/{id}/questions/{qid}", "204")
    call(
        c,
        "DELETE",
        f"/api/exams/{eids['main']}/questions/{qids['prog']}",
        expected=204,
        token=admin,
        describe=lambda b: "removed",
    )

    c = R.case("EX-17", "移除不存在的题目关联", "DELETE", "/api/exams/{id}/questions/{qid}", "404")
    call(
        c,
        "DELETE",
        f"/api/exams/{eids['main']}/questions/{qids['prog']}",
        expected=404,
        token=admin,
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("EX-18", "重新加入编程题", "POST", "/api/exams/{id}/questions", "201")
    call(
        c,
        "POST",
        f"/api/exams/{eids['main']}/questions",
        expected=201,
        token=admin,
        json_body={"question_id": qids["prog"], "position": 4, "score": 30},
        describe=lambda b: f"question_id={b.get('question_id')}",
    )

    c = R.case("EX-19", "空考试不能发布", "POST", "/api/exams/{id}/publish", "400")
    body = call(
        c,
        "POST",
        "/api/exams",
        expected=201,
        token=admin,
        json_body={"title": "空考试", "duration_minutes": 30},
        describe=lambda b: f"id={b.get('id')}",
    )
    empty_id = body.get("id") if body else 0
    eids["empty"] = empty_id
    c2 = R.case("EX-19b", "空考试发布被拒绝", "POST", "/api/exams/{id}/publish", "400")
    call(
        c2,
        "POST",
        f"/api/exams/{empty_id}/publish",
        expected=400,
        token=admin,
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("EX-20", "发布考试", "POST", "/api/exams/{id}/publish", "200 + status=PUBLISHED")
    call(
        c,
        "POST",
        f"/api/exams/{eids['main']}/publish",
        expected=200,
        token=admin,
        check=lambda b: b.get("status") == "PUBLISHED" and b.get("question_count") == 4,
        describe=lambda b: f"status={b.get('status')} questions={b.get('question_count')}",
    )

    c = R.case("EX-21", "重复发布被拒绝", "POST", "/api/exams/{id}/publish", "409")
    call(
        c,
        "POST",
        f"/api/exams/{eids['main']}/publish",
        expected=409,
        token=admin,
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("EX-22", "已发布考试不能 PATCH", "PATCH", "/api/exams/{id}", "409")
    call(
        c,
        "PATCH",
        f"/api/exams/{eids['main']}",
        expected=409,
        token=admin,
        json_body={"title": "改名尝试"},
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("EX-23", "已发布考试不能删除", "DELETE", "/api/exams/{id}", "409")
    call(
        c,
        "DELETE",
        f"/api/exams/{eids['main']}",
        expected=409,
        token=admin,
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("EX-24", "已发布考试不能组卷", "POST", "/api/exams/{id}/questions", "409")
    call(
        c,
        "POST",
        f"/api/exams/{eids['main']}/questions",
        expected=409,
        token=admin,
        json_body={"question_id": qids["single"], "position": 9, "score": 10},
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("EX-25", "管理员列表可见草稿", "GET", "/api/exams", "200")
    call(
        c,
        "GET",
        "/api/exams",
        expected=200,
        token=admin,
        check=lambda b: any(i["status"] == "DRAFT" for i in b.get("items", [])),
        describe=lambda b: f"total={b.get('total')} (含草稿)",
    )

    c = R.case("EX-26", "学生列表只见已发布", "GET", "/api/exams", "200 + 无草稿")
    call(
        c,
        "GET",
        "/api/exams",
        expected=200,
        token=student,
        check=lambda b: all(i["status"] == "PUBLISHED" for i in b.get("items", [])),
        describe=lambda b: f"total={b.get('total')} (草稿不可见)",
    )

    c = R.case("EX-27", "学生无法用 status 筛选绕过草稿隐藏", "GET", "/api/exams?status=DRAFT", "200 + 无草稿")
    call(
        c,
        "GET",
        "/api/exams",
        expected=200,
        token=student,
        params={"status": "DRAFT"},
        check=lambda b: all(i["status"] == "PUBLISHED" for i in b.get("items", [])),
        describe=lambda b: f"total={b.get('total')} (仍无草稿)",
    )

    c = R.case("EX-28", "学生访问草稿考试详情返回 404", "GET", "/api/exams/{id}", "404")
    call(
        c,
        "GET",
        f"/api/exams/{empty_id}",
        expected=404,
        token=student,
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("EX-29", "PATCH 草稿考试标题", "PATCH", "/api/exams/{id}", "200")
    call(
        c,
        "PATCH",
        f"/api/exams/{empty_id}",
        expected=200,
        token=admin,
        json_body={"title": "空考试（已改名）"},
        check=lambda b: b.get("title") == "空考试（已改名）",
        describe=lambda b: f"title={b.get('title')}",
    )

    c = R.case("EX-30", "PATCH 未知字段被拒绝", "PATCH", "/api/exams/{id}", "422")
    call(
        c,
        "PATCH",
        f"/api/exams/{empty_id}",
        expected=422,
        token=admin,
        json_body={"bogus": 1},
        describe=lambda b: "validation error",
    )

    c = R.case("EX-31", "学生无权 PATCH 考试", "PATCH", "/api/exams/{id}", "403")
    call(
        c,
        "PATCH",
        f"/api/exams/{empty_id}",
        expected=403,
        token=student,
        json_body={"title": "hacked"},
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("EX-32", "删除草稿考试", "DELETE", "/api/exams/{id}", "204")
    call(
        c,
        "DELETE",
        f"/api/exams/{empty_id}",
        expected=204,
        token=admin,
        describe=lambda b: "deleted",
    )

    c = R.case("EX-33", "删除不存在的考试", "DELETE", "/api/exams/999999", "404")
    call(
        c,
        "DELETE",
        "/api/exams/999999",
        expected=404,
        token=admin,
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("EX-34", "被考试引用的题目禁止删除", "DELETE", "/api/questions/{id}", "409")
    call(
        c,
        "DELETE",
        f"/api/questions/{qids['single']}",
        expected=409,
        token=admin,
        describe=lambda b: str(b.get("detail")),
    )

    return eids


def test_attempts(admin: str, student: str, eids: dict[str, int], qids: dict[str, int]) -> None:
    m = R.module("06 作答与判分 / Attempts & Grading")
    exam_id = eids["main"]

    c = R.case("AT-01", "管理员不能开始作答", "POST", "/api/exams/{id}/attempts", "403")
    call(
        c,
        "POST",
        f"/api/exams/{exam_id}/attempts",
        expected=403,
        token=admin,
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("AT-02", "学生开始考试（快照 max_score）", "POST", "/api/exams/{id}/attempts", "201")
    body = call(
        c,
        "POST",
        f"/api/exams/{exam_id}/attempts",
        expected=201,
        token=student,
        check=lambda b: b.get("status") == "IN_PROGRESS" and b.get("max_score") == 75 and "server_now" in b,
        describe=lambda b: f"id={b.get('id')} status={b.get('status')} max_score={b.get('max_score')} server_now同步",
    )
    attempt_id = body.get("id") if body else 0

    c = R.case("AT-02b", "进行中重复开始返回同一份作答（200 恢复）", "POST", "/api/exams/{id}/attempts", "200 同一id")
    call(
        c,
        "POST",
        f"/api/exams/{exam_id}/attempts",
        expected=200,
        token=student,
        check=lambda b: b.get("id") == attempt_id and b.get("status") == "IN_PROGRESS",
        describe=lambda b: f"resume id={b.get('id')} (不再开第二份并行作答)",
    )

    c = R.case("AT-03", "未发布考试不能作答", "POST", "/api/exams/{id}/attempts", "404")
    call(
        c,
        "POST",
        "/api/exams/999999/attempts",
        expected=404,
        token=student,
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("AT-04", "获取作答详情", "GET", "/api/attempts/{id}", "200")
    call(
        c,
        "GET",
        f"/api/attempts/{attempt_id}",
        expected=200,
        token=student,
        check=lambda b: b.get("attempt", {}).get("id") == attempt_id,
        describe=lambda b: f"attempt id={b.get('attempt', {}).get('id')}",
    )

    c = R.case("AT-05", "未交卷不能查看成绩", "GET", "/api/attempts/{id}/result", "409")
    call(
        c,
        "GET",
        f"/api/attempts/{attempt_id}/result",
        expected=409,
        token=student,
        describe=lambda b: str(b.get("detail")),
    )

    # fetch exam question links to get exam_question_id values
    links = client.get(
        f"/api/exams/{exam_id}/questions", headers={"Authorization": f"Bearer {student}"}
    ).json()
    link_by_qid = {i["question_id"]: i for i in links.get("items", [])}
    # exam_question ids are the ExamQuestion.id; the list endpoint exposes question_id.
    # We need actual ExamQuestion.id -> query via db
    from sqlalchemy import select as sa_select

    from app.exam_models import ExamQuestion

    with SessionLocal() as db:
        eq_rows = db.execute(
            sa_select(ExamQuestion).where(ExamQuestion.exam_id == exam_id).order_by(ExamQuestion.position)
        ).scalars().all()
    eq = {row.question_id: row.id for row in eq_rows}

    q_single = eq.get(qids["single"])
    q_multi = eq.get(qids["multi"])
    q_tf = eq.get(qids["truefalse"])
    q_prog = eq.get(qids["prog"])

    c = R.case("AT-06", "保存单选答案", "PUT", "/api/attempts/{id}/answers", "200")
    call(
        c,
        "PUT",
        f"/api/attempts/{attempt_id}/answers",
        expected=200,
        token=student,
        json_body={"exam_question_id": q_single, "answer": "B"},
        check=lambda b: b.get("answer") == "B" and b.get("earned_score") is None,
        describe=lambda b: f"answer={b.get('answer')} (未交卷不判分)",
    )

    c = R.case("AT-07", "保存答案时可覆盖", "PUT", "/api/attempts/{id}/answers", "200")
    call(
        c,
        "PUT",
        f"/api/attempts/{attempt_id}/answers",
        expected=200,
        token=student,
        json_body={"exam_question_id": q_single, "answer": "A"},
        check=lambda b: b.get("answer") == "A",
        describe=lambda b: f"answer={b.get('answer')} (已覆盖)",
    )

    c = R.case("AT-08", "保存多选答案", "PUT", "/api/attempts/{id}/answers", "200")
    call(
        c,
        "PUT",
        f"/api/attempts/{attempt_id}/answers",
        expected=200,
        token=student,
        json_body={"exam_question_id": q_multi, "answer": ["A", "C"]},
        describe=lambda b: f"answer={b.get('answer')}",
    )

    c = R.case("AT-09", "保存判断题答案", "PUT", "/api/attempts/{id}/answers", "200")
    call(
        c,
        "PUT",
        f"/api/attempts/{attempt_id}/answers",
        expected=200,
        token=student,
        json_body={"exam_question_id": q_tf, "answer": True},
        describe=lambda b: f"answer={b.get('answer')}",
    )

    c = R.case("AT-10", "保存编程题答案", "PUT", "/api/attempts/{id}/answers", "200")
    call(
        c,
        "PUT",
        f"/api/attempts/{attempt_id}/answers",
        expected=200,
        token=student,
        json_body={"exam_question_id": q_prog, "answer": "def solve():\n    pass"},
        describe=lambda b: f"answer saved ({len(str(b.get('answer')))} chars)",
    )

    c = R.case("AT-11", "保存不属于本考试的题目被拒绝", "PUT", "/api/attempts/{id}/answers", "404")
    call(
        c,
        "PUT",
        f"/api/attempts/{attempt_id}/answers",
        expected=404,
        token=student,
        json_body={"exam_question_id": 999999, "answer": "X"},
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("AT-12", "管理员可查看他人作答（设计如此）", "GET", "/api/attempts/{id}", "200")
    admin_user_token = login(ADMIN_USERNAME, ADMIN_PASSWORD)
    call(
        c,
        "GET",
        f"/api/attempts/{attempt_id}",
        expected=200,
        token=admin_user_token,
        check=lambda b: b.get("attempt", {}).get("id") == attempt_id,
        describe=lambda b: "管理员角色可访问（get_owned_attempt 显式放行 admin）",
    )

    c = R.case("AT-13", "交卷并判分", "POST", "/api/attempts/{id}/submit", "200 + 得分正确")
    call(
        c,
        "POST",
        f"/api/attempts/{attempt_id}/submit",
        expected=200,
        token=student,
        check=lambda b: b.get("status") == "SUBMITTED"
        and b.get("total_score") == 30
        and b.get("max_score") == 75,
        describe=lambda b: (
            f"status={b.get('status')} score={b.get('total_score')}/{b.get('max_score')} "
            "(单选0 + 多选20 + 判断10 + 编程题未判分)"
        ),
    )

    c = R.case("AT-14", "单选答错计 0 分", "GET", "/api/attempts/{id}/result", "200")
    body = call(
        c,
        "GET",
        f"/api/attempts/{attempt_id}/result",
        expected=200,
        token=student,
        check=lambda b: any(
            a["exam_question_id"] == q_single and a["earned_score"] == 0 and a["is_correct"] is False
            for a in b.get("answers", [])
        ),
        describe=lambda b: "单选答错 → 0 分",
    )

    c = R.case("AT-15", "多选全对得满分", "GET", "/api/attempts/{id}/result", "200")
    call(
        c,
        "GET",
        f"/api/attempts/{attempt_id}/result",
        expected=200,
        token=student,
        check=lambda b: any(
            a["exam_question_id"] == q_multi and a["earned_score"] == 20 and a["is_correct"] is True
            for a in b.get("answers", [])
        ),
        describe=lambda b: "多选正确 → 20 分",
    )

    c = R.case("AT-16", "判断题正确", "GET", "/api/attempts/{id}/result", "200")
    call(
        c,
        "GET",
        f"/api/attempts/{attempt_id}/result",
        expected=200,
        token=student,
        check=lambda b: any(
            a["exam_question_id"] == q_tf and a["earned_score"] == 10 and a["is_correct"] is True
            for a in b.get("answers", [])
        ),
        describe=lambda b: "判断正确 → 10 分",
    )

    c = R.case("AT-17", "编程题不判分（等待 Judge0）", "GET", "/api/attempts/{id}/result", "200 + earned_score=null")
    call(
        c,
        "GET",
        f"/api/attempts/{attempt_id}/result",
        expected=200,
        token=student,
        check=lambda b: any(
            a["exam_question_id"] == q_prog
            and a["earned_score"] is None
            and a["is_correct"] is None
            for a in b.get("answers", [])
        ),
        describe=lambda b: "编程题 earned_score=null（Judge0 未接入）",
    )

    c = R.case("AT-18", "交卷后不能再保存答案", "PUT", "/api/attempts/{id}/answers", "409")
    call(
        c,
        "PUT",
        f"/api/attempts/{attempt_id}/answers",
        expected=409,
        token=student,
        json_body={"exam_question_id": q_single, "answer": "B"},
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("AT-19", "重复交卷被拒绝", "POST", "/api/attempts/{id}/submit", "409")
    call(
        c,
        "POST",
        f"/api/attempts/{attempt_id}/submit",
        expected=409,
        token=student,
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("AT-20", "交卷后再次开始同一考试被拒绝（一人一场一次）", "POST", "/api/exams/{id}/attempts", "409")
    call(
        c,
        "POST",
        f"/api/exams/{exam_id}/attempts",
        expected=409,
        token=student,
        describe=lambda b: str(b.get("detail")),
    )
    # Blank-paper grading is verified with a second student so the
    # one-attempt-per-student rule stays intact.
    other = client.post(
        "/api/auth/register",
        json={
            "username": "other_stu",
            "email": "other_stu@example.com",
            "password": "OtherStuPass123",
        },
    )
    other_token = login("other_stu", "OtherStuPass123")
    c = R.case("AT-20b", "第二名学生开考（空白卷对照组）", "POST", "/api/exams/{id}/attempts", "201")
    body2 = call(
        c,
        "POST",
        f"/api/exams/{exam_id}/attempts",
        expected=201,
        token=other_token,
        describe=lambda b: f"new attempt id={b.get('id')}",
    )
    a2 = body2.get("id") if body2 else 0
    c2 = R.case("AT-20c", "全部未答交卷得 0 分", "POST", "/api/attempts/{id}/submit", "200 + total_score=0")
    call(
        c2,
        "POST",
        f"/api/attempts/{a2}/submit",
        expected=200,
        token=other_token,
        check=lambda b: b.get("total_score") == 0
        and len(b.get("answers", [])) == 4
        and all(a["answer"] is None for a in b.get("answers", [])),
        describe=lambda b: f"total_score={b.get('total_score')} answers={len(b.get('answers', []))}",
    )

    c = R.case("AT-20d", "我的作答列表可见（学生历史入口）", "GET", "/api/attempts/mine", "200")
    call(
        c,
        "GET",
        "/api/attempts/mine",
        expected=200,
        token=student,
        check=lambda b: any(i.get("id") == attempt_id for i in b.get("items", [])),
        describe=lambda b: f"total={b.get('total')} (包含本次作答)",
    )

    c = R.case("AT-20e", "管理员可查看本场考试全部作答（阅卷入口）", "GET", "/api/exams/{id}/attempts", "200")
    call(
        c,
        "GET",
        f"/api/exams/{exam_id}/attempts",
        expected=200,
        token=admin,
        check=lambda b: b.get("exam_id") == exam_id and b.get("total", 0) >= 2,
        describe=lambda b: f"total={b.get('total')} (覆盖两名学生)",
    )

    c = R.case("AT-21", "不存在的作答返回 404", "GET", "/api/attempts/999999", "404")
    call(
        c,
        "GET",
        "/api/attempts/999999",
        expected=404,
        token=student,
        describe=lambda b: str(b.get("detail")),
    )

    c = R.case("AT-22", "未登录不能访问作答", "GET", "/api/attempts/{id}", "401")
    call(
        c,
        "GET",
        f"/api/attempts/{attempt_id}",
        expected=401,
        describe=lambda b: str(b.get("detail")),
    )

    # A second student must not see the first student's attempt.
    # other_stu was registered in AT-20b; reuse that token (re-registering
    # the same username would 409 and is unnecessary).
    c = R.case("AT-23", "学生之间作答隔离（他人作答返回 404）", "GET", "/api/attempts/{id}", "404")
    call(
        c,
        "GET",
        f"/api/attempts/{attempt_id}",
        expected=404,
        token=other_token,
        describe=lambda b: "404 (不泄漏他人作答是否存在)",
    )

    c = R.case("AT-24", "学生之间交卷隔离（他人作答不能交卷）", "POST", "/api/attempts/{id}/submit", "404")
    call(
        c,
        "POST",
        f"/api/attempts/{attempt_id}/submit",
        expected=404,
        token=other_token,
        describe=lambda b: "404",
    )


def test_grading_unit() -> None:
    """Directly unit-test grade_answer() branches."""
    from app.attempt_routes import grade_answer

    m = R.module("07 判分规则单元测试 / Grading Rules")

    checks = [
        ("GR-01", "单选 忽略大小写相等", grade_answer("SINGLE_CHOICE", "B", "b"), (True, True)),
        ("GR-02", "单选 不同答案", grade_answer("SINGLE_CHOICE", "B", "A"), (False, False)),
        ("GR-03", "单选 忽略首尾空白", grade_answer("SINGLE_CHOICE", "B", "  b  "), (True, True)),
        ("GR-04", "多选 集合相等（顺序无关）", grade_answer("MULTIPLE_CHOICE", ["A", "C"], ["C", "A"]), (True, True)),
        ("GR-05", "多选 缺少选项", grade_answer("MULTIPLE_CHOICE", ["A", "C"], ["A"]), (False, False)),
        ("GR-06", "多选 多余选项", grade_answer("MULTIPLE_CHOICE", ["A"], ["A", "B"]), (False, False)),
        ("GR-07", "判断题 true", grade_answer("TRUE_FALSE", True, True), (True, True)),
        ("GR-08", "判断题 false", grade_answer("TRUE_FALSE", False, True), (False, False)),
        ("GR-09", "填空 命中首选答案", grade_answer("FILL_BLANK", ["dict", "字典"], "dict"), (True, True)),
        ("GR-10", "填空 命中备选答案", grade_answer("FILL_BLANK", ["dict", "字典"], "字典"), (True, True)),
        ("GR-11", "填空 答案不匹配", grade_answer("FILL_BLANK", "dict", "list"), (False, False)),
        ("GR-12", "填空 字符串答案（单值）", grade_answer("FILL_BLANK", "dict", "DICT"), (True, True)),
        ("GR-13", "编程题暂不判分", grade_answer("PROGRAMMING", None, "code"), (None, None)),
        ("GR-14", "未知题型判错", grade_answer("UNKNOWN_TYPE", "x", "x"), (False, False)),
        ("GR-15", "单选 None 提交", grade_answer("SINGLE_CHOICE", "B", None), (False, False)),
        ("GR-16", "多选 非列表提交", grade_answer("MULTIPLE_CHOICE", ["A"], "A"), (False, False)),
    ]

    for cid, name, (earned, correct), expected in checks:
        c = R.case(cid, name, "UNIT", "grade_answer()", str(expected))
        actual = (earned, correct)
        c.actual_status = 200
        c.passed = actual == expected
        c.detail = f"expected {expected}, got {actual}"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json-only", action="store_true")
    args = parser.parse_args()

    print("Resetting test data ...", flush=True)
    reset_data()

    print("Running test modules ...", flush=True)
    test_health()
    admin, student = test_auth()
    tag_ids = test_tags(admin, student)
    qids = test_questions(admin, student, tag_ids)
    eids = test_exams(admin, student, qids)
    test_attempts(admin, student, eids, qids)
    test_grading_unit()

    payload = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "modules": [
            {
                "name": m.name,
                "passed": m.passed,
                "failed": m.failed,
                "cases": [asdict(c) for c in m.cases],
            }
            for m in R.modules
        ],
        "total_passed": R.total_passed,
        "total_failed": R.total_failed,
        "total": len(R.all_cases),
    }

    with open("/tmp/api_test_results.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    if not args.json_only:
        print()
        print("=" * 70)
        for m in R.modules:
            print(f"{m.name}: {m.passed}/{len(m.cases)} passed, {m.failed} failed")
        print("=" * 70)
        print(f"TOTAL: {R.total_passed}/{len(R.all_cases)} passed, {R.total_failed} failed")
        print()
        if R.total_failed:
            print("FAILURES:")
            for c in R.all_cases:
                if not c.passed:
                    print(f"  [{c.id}] {c.module} / {c.name}")
                    print(f"        {c.detail or c.error}")

    return 0 if R.total_failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())

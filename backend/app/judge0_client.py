"""HTTP client for Judge0 CE. Never executes student code locally."""

from __future__ import annotations

from typing import Any

import httpx

from .config import settings
from .judge0_limiter import acquire_judge0_slot, release_judge0_slot

# System language key → Judge0 CE language_id (common community edition IDs).
LANGUAGE_IDS: dict[str, int] = {
    "c": 50,
    "cpp": 54,
    "c++": 54,
    "cpp17": 54,
    "python": 71,
    "python3": 71,
    "java": 62,
    "java17": 62,
    "javascript": 63,
    "js": 63,
    "go": 60,
    "rust": 73,
}


def resolve_language_id(language: str | None) -> int | None:
    if not language:
        return None
    return LANGUAGE_IDS.get(language.strip().lower())


def normalize_output(text: str | None) -> str:
    if text is None:
        return ""
    normalized = text.replace("\r\n", "\n").replace("\r", "\n")
    lines = [line.rstrip() for line in normalized.split("\n")]
    while lines and lines[-1] == "":
        lines.pop()
    return "\n".join(lines)


class Judge0Error(Exception):
    """Judge0 request failed or returned an unusable payload."""


def submit_and_wait(
    *,
    source_code: str,
    language_id: int,
    stdin: str,
    expected_output: str,
    time_limit_ms: int,
    memory_limit_kb: int,
) -> dict[str, Any]:
    """Submit one case with wait=true and return the Judge0 JSON body."""
    if not settings.judge0_enabled:
        raise Judge0Error("Judge0 is disabled")

    cpu_seconds = max(0.1, min(time_limit_ms / 1000.0, 20.0))
    memory_kb = max(128, min(int(memory_limit_kb), 512000))
    url = settings.judge0_url.rstrip("/") + "/submissions"
    headers: dict[str, str] = {"Content-Type": "application/json"}
    if settings.judge0_auth_token:
        headers["X-Auth-Token"] = settings.judge0_auth_token

    payload = {
        "source_code": source_code,
        "language_id": language_id,
        "stdin": stdin or "",
        "expected_output": expected_output or "",
        "cpu_time_limit": cpu_seconds,
        "memory_limit": memory_kb,
    }
    if not acquire_judge0_slot(timeout=2.0):
        raise Judge0Error("评测队列繁忙，请稍后重试")

    try:
        with httpx.Client(timeout=settings.judge0_timeout_seconds) as client:
            response = client.post(
                url,
                params={"base64_encoded": "false", "wait": "true"},
                headers=headers,
                json=payload,
            )
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPError as exc:
        raise Judge0Error(f"Judge0 request failed: {exc}") from exc
    finally:
        release_judge0_slot()

    if not isinstance(data, dict):
        raise Judge0Error("Judge0 returned a non-object payload")
    return data


def case_passed(result: dict[str, Any], expected_output: str) -> bool:
    status = result.get("status") or {}
    status_id = status.get("id") if isinstance(status, dict) else None
    if status_id == 3:
        return True
    # Fallback: compare normalized stdout when Judge0 did not set expected match.
    stdout = result.get("stdout")
    if status_id == 3 or (
        isinstance(stdout, str)
        and normalize_output(stdout) == normalize_output(expected_output)
        and status_id in {3, None}
    ):
        return normalize_output(stdout) == normalize_output(expected_output)
    return False

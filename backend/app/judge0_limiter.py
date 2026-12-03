"""In-process concurrency + per-user rate limits for Judge0 calls."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque

from fastapi import HTTPException

from .config import settings

_semaphore: threading.BoundedSemaphore | None = None
_semaphore_size: int | None = None
_lock = threading.Lock()
_user_hits: dict[int, deque[float]] = defaultdict(deque)


def _get_semaphore() -> threading.BoundedSemaphore:
    global _semaphore, _semaphore_size
    size = max(1, int(settings.judge0_max_concurrent or 1))
    with _lock:
        if _semaphore is None or _semaphore_size != size:
            _semaphore = threading.BoundedSemaphore(size)
            _semaphore_size = size
        return _semaphore


def acquire_judge0_slot(*, timeout: float = 0.05) -> bool:
    """Try to take a global concurrency slot. Returns False if busy."""
    return _get_semaphore().acquire(blocking=True, timeout=timeout)


def release_judge0_slot() -> None:
    try:
        _get_semaphore().release()
    except ValueError:
        # Released more than acquired — ignore.
        pass


def check_user_judge_rate(user_id: int) -> None:
    """Raise 429 when the user exceeds JUDGE0_USER_RATE_PER_MINUTE."""
    limit = max(1, int(settings.judge0_user_rate_per_minute or 1))
    now = time.monotonic()
    window = 60.0
    with _lock:
        hits = _user_hits[user_id]
        while hits and now - hits[0] > window:
            hits.popleft()
        if len(hits) >= limit:
            raise HTTPException(
                status_code=429,
                detail=f"评测请求过于频繁，请稍后再试（每分钟最多 {limit} 次）",
            )
        hits.append(now)


def reset_limiter_for_tests() -> None:
    """Clear limiter state between unit tests."""
    global _semaphore, _semaphore_size
    with _lock:
        _user_hits.clear()
        _semaphore = None
        _semaphore_size = None

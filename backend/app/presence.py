"""Student online presence helpers (last_seen_at)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from .models import User

# Students with activity within this window count as online.
ONLINE_WINDOW = timedelta(minutes=5)
# Avoid writing last_seen on every request.
TOUCH_MIN_INTERVAL = timedelta(seconds=45)


def touch_last_seen(db: Session, user: User, *, force: bool = False) -> None:
    """Update user.last_seen_at if stale enough (or force)."""
    now = datetime.now(timezone.utc)
    previous = user.last_seen_at
    if previous is not None and previous.tzinfo is None:
        previous = previous.replace(tzinfo=timezone.utc)
    if not force and previous is not None and now - previous < TOUCH_MIN_INTERVAL:
        return
    user.last_seen_at = now
    db.add(user)
    db.commit()
    db.refresh(user)


def online_since(now: datetime | None = None) -> datetime:
    clock = now or datetime.now(timezone.utc)
    return clock - ONLINE_WINDOW

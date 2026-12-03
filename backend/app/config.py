import json
from typing import Annotated, Any

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict


def _parse_cors_origins(value: Any) -> list[str]:
    """Accept JSON lists or comma-separated plain strings from .env."""
    if value is None:
        return ["http://localhost:5173"]
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        if text.startswith("["):
            parsed = json.loads(text)
            if not isinstance(parsed, list):
                raise ValueError("CORS_ORIGINS JSON must be a list")
            return [str(item).strip() for item in parsed if str(item).strip()]
        return [part.strip() for part in text.split(",") if part.strip()]
    raise ValueError("CORS_ORIGINS must be a list or comma-separated string")


class Settings(BaseSettings):
    """Runtime settings.

    Values come from environment variables (12-factor). In containers the
    env file is not mounted — variables are injected by Docker Compose.
    """

    database_url: str = "postgresql+psycopg://testsite:testsite@localhost:5432/testsite"
    secret_key: str
    access_token_expire_minutes: int = 60
    # Plain `.env` form works: CORS_ORIGINS=http://localhost:5173
    # Multiple: CORS_ORIGINS=https://a.com,https://b.com
    # JSON also works: CORS_ORIGINS=["https://a.com","https://b.com"]
    # NoDecode: pydantic-settings would otherwise require JSON for list fields.
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173"]
    # Optional alias used by production compose (comma-separated).
    cors_origins_raw: str | None = None

    # Trust X-Forwarded-* headers so the client IP and scheme survive the
    # reverse proxy in front of the API container.
    trust_proxy_headers: bool = True

    # Local filesystem for question images and score-export files.
    upload_dir: str = "uploads"
    # Shared by media upload and Word/Excel import (override via MAX_UPLOAD_BYTES).
    max_upload_bytes: int = 10 * 1024 * 1024
    # Published exams are archived this many days after ends_at.
    archive_after_days: int = 365

    # Judge0 CE sandbox for programming auto-grading (never exec in API process).
    judge0_enabled: bool = False
    judge0_url: str = "http://localhost:2358"
    judge0_auth_token: str | None = None
    judge0_timeout_seconds: int = 60
    judge0_max_cases: int = 50
    # Process-wide concurrent Judge0 case submissions (semaphore).
    judge0_max_concurrent: int = 4
    # Per-user run/submit calls allowed per rolling minute (exam/homework).
    judge0_user_rate_per_minute: int = 20

    # Student self-registration: False = write student_signups then auto-sync to students.
    # True = keep PENDING on student_signups until admin approves (then sync).
    student_registration_require_review: bool = False

    model_config = SettingsConfigDict(env_file="../.env", extra="ignore")

    @field_validator("cors_origins", mode="before")
    @classmethod
    def validate_cors_origins(cls, value: Any) -> list[str]:
        return _parse_cors_origins(value)

    def model_post_init(self, __context: object) -> None:
        if self.cors_origins_raw:
            origins = [o.strip() for o in self.cors_origins_raw.split(",") if o.strip()]
            if origins:
                self.cors_origins = origins


settings = Settings()

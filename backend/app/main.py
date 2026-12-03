"""Backend application entry point.

Production notes:
- Schema is owned by Alembic; never create tables on startup.
- Static files are served by Nginx in front of this service, so this app
  only exposes the JSON API and the health probe.
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from . import (  # noqa: F401
    announcement_models,
    attempt_models,
    chat_models,
    exam_models,
    feedback_models,
    models,
    org_models,
    practice_models,
    question_models,
)
from .announcement_routes import router as announcement_router
from .attempt_routes import router as attempt_router
from .config import settings
from .db import Base, engine
from .department_routes import router as department_router
from .exam_entry_routes import router as exam_entry_router
from .exam_publish_routes import router as exam_publish_router
from .exam_question_routes import router as exam_question_router
from .exam_routes import router as exam_router
from .chat_routes import router as chat_router
from .feedback_routes import router as feedback_router
from .grading_routes import router as grading_router
from .media_routes import router as media_router
from .org_routes import router as org_router
from .paper_generation import router as paper_generation_router
from .practice_routes import router as practice_router
from .practice_plan_routes import router as practice_plan_router
from .admin_practice_routes import router as admin_practice_router
from .question_routes import router as question_router
from .question_import import router as question_import_router
from .paper_import_routes import router as paper_import_router
from .recycle_routes import router as recycle_router
from .routes import router
from .score_export_routes import router as score_export_router
from .analytics_routes import router as analytics_router
from .category_routes import router as category_router
from .stage_routes import router as stage_router
from .student_routes import router as student_router
from .grade_routes import router as grade_router
from .learning_material_routes import router as learning_material_router
from .roster_routes import router as roster_router
from .homework_routes import router as homework_router
# Ensure models are registered on Base.metadata for create_all / Alembic.
from . import grade_models as _grade_models  # noqa: F401
from . import learning_material_models as _learning_material_models  # noqa: F401
from . import roster_models as _roster_models  # noqa: F401
from . import student_signup_models as _student_signup_models  # noqa: F401
from . import homework_models as _homework_models  # noqa: F401


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Database schema is managed by Alembic; do not create tables on startup.
    yield


app = FastAPI(
    title="Test WebSite API",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

if settings.trust_proxy_headers:
    # Correct client IP / scheme behind the Nginx reverse proxy.
    # Uvicorn's own middleware handles X-Forwarded-For / X-Forwarded-Proto.
    app.add_middleware(
        ProxyHeadersMiddleware,
        trusted_hosts="*",
    )

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# JSON responses are compressible; keeps the exam payload small on slow links.
app.add_middleware(GZipMiddleware, minimum_size=1024)

app.include_router(router, prefix="/api")
app.include_router(department_router, prefix="/api")
app.include_router(student_router, prefix="/api")
app.include_router(announcement_router, prefix="/api")
app.include_router(feedback_router, prefix="/api")
app.include_router(chat_router, prefix="/api")
app.include_router(question_router, prefix="/api")
app.include_router(stage_router, prefix="/api")
app.include_router(category_router, prefix="/api")
app.include_router(question_import_router, prefix="/api")
app.include_router(paper_import_router, prefix="/api")
app.include_router(recycle_router, prefix="/api")
app.include_router(org_router, prefix="/api")
app.include_router(exam_router, prefix="/api")
app.include_router(paper_generation_router, prefix="/api")
app.include_router(exam_question_router, prefix="/api")
app.include_router(exam_publish_router, prefix="/api")
app.include_router(exam_entry_router, prefix="/api")
app.include_router(attempt_router, prefix="/api")
app.include_router(practice_router, prefix="/api")
app.include_router(practice_plan_router, prefix="/api")
app.include_router(admin_practice_router, prefix="/api")
app.include_router(media_router, prefix="/api")
app.include_router(grading_router, prefix="/api")
app.include_router(grade_router, prefix="/api")
app.include_router(learning_material_router, prefix="/api")
app.include_router(roster_router, prefix="/api")
app.include_router(score_export_router, prefix="/api")
app.include_router(analytics_router, prefix="/api")
app.include_router(homework_router, prefix="/api")


@app.get("/health")
def health():
    """Liveness probe used by Docker and the load balancer."""
    return {"status": "ok"}


@app.get("/api/health")
def api_health():
    """Health endpoint reachable through the public Nginx location."""
    return {"status": "ok"}


@app.exception_handler(500)
def internal_error_handler(request, exc):  # noqa: ARG001
    """Never leak stack traces to the browser."""
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})

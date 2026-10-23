from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .config import settings
from .db import Base, engine
from . import models
from .routes import router
from .question_routes import router as question_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Database schema is managed by Alembic; do not create tables on startup
    yield

app = FastAPI(title="Test WebSite API", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.include_router(router, prefix="/api")
app.include_router(question_router, prefix="/api")

@app.get("/health")
def health():
    return {"status": "ok"}

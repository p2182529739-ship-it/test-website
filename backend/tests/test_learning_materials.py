"""Learning materials upload + student visibility."""

from io import BytesIO

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.learning_material_models import LearningMaterial
from app.learning_material_routes import router as materials_router
from app.models import User
from app.org_models import Organization
from app.security import current_user, hash_password, require_admin


def _setup():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with Session() as db:
        db.add(Organization(id=1, name="org"))
        admin = User(
            username="admin",
            email="a@e.com",
            password_hash=hash_password("password123"),
            role="admin",
            org_id=1,
        )
        student = User(
            username="stu",
            email="s@e.com",
            password_hash=hash_password("password123"),
            role="student",
            org_id=1,
        )
        db.add_all([admin, student])
        db.commit()
        ids = {"admin": admin.id, "student": student.id}

    app = FastAPI()
    app.include_router(materials_router, prefix="/api")
    state = {"actor": "admin"}

    def _db():
        db = Session()
        try:
            yield db
        finally:
            db.close()

    def _user():
        db = Session()
        try:
            name = "admin" if state["actor"] == "admin" else "stu"
            return db.scalar(select(User).where(User.username == name))
        finally:
            db.close()

    app.dependency_overrides[get_db] = _db
    app.dependency_overrides[current_user] = _user
    app.dependency_overrides[require_admin] = _user
    return app, Session, ids, state


def test_admin_upload_student_sees_published_only(tmp_path, monkeypatch):
    from app import learning_material_routes as routes

    monkeypatch.setattr(routes, "materials_dir", lambda: tmp_path)

    app, Session, ids, state = _setup()
    client = TestClient(app)

    state["actor"] = "admin"
    published = client.post(
        "/api/admin/learning-materials",
        data={"title": "课件一", "description": "第一章", "is_published": "true"},
        files={"file": ("notes.pdf", BytesIO(b"%PDF-demo"), "application/pdf")},
    )
    assert published.status_code == 201, published.text
    hidden = client.post(
        "/api/admin/learning-materials",
        data={"title": "草稿资料", "is_published": "false"},
        files={"file": ("draft.txt", BytesIO(b"secret"), "text/plain")},
    )
    assert hidden.status_code == 201

    state["actor"] = "student"
    listed = client.get("/api/learning-materials")
    assert listed.status_code == 200
    body = listed.json()
    assert body["total"] == 1
    assert body["items"][0]["title"] == "课件一"

    mid = body["items"][0]["id"]
    download = client.get(f"/api/learning-materials/{mid}/download")
    assert download.status_code == 200
    assert download.content.startswith(b"%PDF")

    hidden_id = hidden.json()["id"]
    denied = client.get(f"/api/learning-materials/{hidden_id}/download")
    assert denied.status_code == 404

    with Session() as db:
        assert db.scalar(select(LearningMaterial).where(LearningMaterial.id == mid)) is not None

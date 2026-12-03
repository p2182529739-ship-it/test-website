"""Media assets: binary stored in DB, opaque asset:// refs, auth download."""

from io import BytesIO

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.media_routes import router as media_router
from app.models import User
from app.org_models import Organization
from app.question_models import QuestionAsset
from app.security import current_user, hash_password, require_admin
from app.storage import media_dir


PNG_1X1 = (
    b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
    b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00"
    b"\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
)


def _setup():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        org = Organization(id=1, name="默认组织")
        admin = User(
            username="admin",
            email="admin@example.com",
            password_hash=hash_password("password123"),
            role="admin",
            org_id=1,
        )
        student = User(
            username="student",
            email="student@example.com",
            password_hash=hash_password("password123"),
            role="student",
            org_id=1,
        )
        db.add_all([org, admin, student])
        db.commit()
        ids = {"admin_id": admin.id, "student_id": student.id}

    app = FastAPI()
    app.include_router(media_router, prefix="/api")

    def override_db():
        with TestingSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    return app, TestingSession, engine, ids


def test_upload_stores_bytes_in_db_and_returns_asset_ref():
    app, TestingSession, engine, ids = _setup()
    client = TestClient(app)

    def as_admin():
        with TestingSession() as db:
            return db.get(User, ids["admin_id"])

    def as_student():
        with TestingSession() as db:
            return db.get(User, ids["student_id"])

    app.dependency_overrides[require_admin] = as_admin
    app.dependency_overrides[current_user] = as_admin

    files = {"file": ("dot.png", BytesIO(PNG_1X1), "image/png")}
    upload = client.post("/api/admin/media/upload", files=files)
    assert upload.status_code == 201, upload.text
    body = upload.json()
    assert body["ref"].startswith("asset://")
    assert body["storage_key"] in body["ref"]
    assert body["size_bytes"] == len(PNG_1X1)
    # Must not advertise a host-local path as the content reference.
    assert "/api/media/" not in body["ref"]
    assert not body["ref"].startswith("/")

    with TestingSession() as db:
        asset = db.query(QuestionAsset).filter(QuestionAsset.storage_key == body["storage_key"]).one()
        assert asset.data is not None
        assert bytes(asset.data) == PNG_1X1
        # Upload must not require a shared disk file to succeed.
        disk = media_dir() / asset.storage_key
        assert not disk.is_file()

    # Authenticated student can download the bytes from DB.
    app.dependency_overrides[current_user] = as_student
    download = client.get(f"/api/media/{body['storage_key']}")
    assert download.status_code == 200
    assert download.content == PNG_1X1
    assert download.headers["content-type"].startswith("image/png")

    engine.dispose()


def test_get_media_accepts_non_ascii_original_name():
    """Excel import names like excel-单选题-r2-1.png must not 500 on download."""
    app, TestingSession, engine, ids = _setup()
    client = TestClient(app)

    def as_student():
        with TestingSession() as db:
            return db.get(User, ids["student_id"])

    app.dependency_overrides[current_user] = as_student

    key = "img_cn_name_test.png"
    with TestingSession() as db:
        db.add(
            QuestionAsset(
                question_id=None,
                org_id=1,
                created_by=ids["admin_id"],
                storage_key=key,
                original_name="excel-单选题-r2-1.png",
                content_type="image/png",
                size_bytes=len(PNG_1X1),
                data=PNG_1X1,
            )
        )
        db.commit()

    resp = client.get(f"/api/media/{key}")
    assert resp.status_code == 200, resp.text
    assert resp.content == PNG_1X1
    disposition = resp.headers.get("content-disposition", "")
    assert "filename=" in disposition
    assert "UTF-8''" in disposition

    engine.dispose()


def test_legacy_disk_asset_backfills_db_on_get():
    app, TestingSession, engine, ids = _setup()
    client = TestClient(app)

    def as_admin():
        with TestingSession() as db:
            return db.get(User, ids["admin_id"])

    app.dependency_overrides[require_admin] = as_admin
    app.dependency_overrides[current_user] = as_admin

    key = "img_legacy_test.png"
    path = media_dir() / key
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(PNG_1X1)

    with TestingSession() as db:
        db.add(
            QuestionAsset(
                question_id=None,
                org_id=1,
                created_by=ids["admin_id"],
                storage_key=key,
                original_name="legacy.png",
                content_type="image/png",
                size_bytes=len(PNG_1X1),
                data=None,
            )
        )
        db.commit()

    try:
        resp = client.get(f"/api/media/{key}")
        assert resp.status_code == 200
        assert resp.content == PNG_1X1

        with TestingSession() as db:
            asset = db.query(QuestionAsset).filter(QuestionAsset.storage_key == key).one()
            assert asset.data is not None
            assert bytes(asset.data) == PNG_1X1
    finally:
        if path.is_file():
            path.unlink()

    engine.dispose()

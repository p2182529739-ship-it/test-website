"""Admin registration with departments and supervisory review."""

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.department_routes import router as department_router
from app.models import Admin, Department, User
from app.org_models import Organization
from app.routes import router as auth_router
from app.security import current_user, require_admin


def _setup():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        db.add(Organization(id=1, name="默认组织"))
        db.add_all(
            [
                Department(
                    id=1,
                    code="SUPERVISORY",
                    name="主管部门",
                    is_supervisory=True,
                    is_system=True,
                    is_active=True,
                    sort_order=1,
                ),
                Department(
                    id=2,
                    code="ACADEMIC",
                    name="教务部门",
                    is_supervisory=False,
                    is_system=True,
                    is_active=True,
                    sort_order=2,
                ),
                Department(
                    id=3,
                    code="INSTRUCTOR",
                    name="讲师部门",
                    is_supervisory=False,
                    is_system=True,
                    is_active=True,
                    sort_order=3,
                ),
            ]
        )
        db.commit()

    app = FastAPI()
    app.include_router(auth_router, prefix="/api")
    app.include_router(department_router, prefix="/api")

    def override_db():
        with TestingSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    return app, TestingSession, engine


def _payload(account: str, phone: str, id_card: str, department_id: int) -> dict:
    return {
        "account": account,
        "password": "password123",
        "real_name": "张三",
        "phone": phone,
        "id_card": id_card,
        "department_id": department_id,
    }


def test_bootstrap_requires_supervisory_then_peer_needs_review():
    app, TestingSession, engine = _setup()
    client = TestClient(app)

    # Cold start with non-supervisory rejected.
    bad = client.post(
        "/api/auth/register/admin",
        json=_payload("admin_x", "13800138000", "110101199001011234", 2),
    )
    assert bad.status_code == 422

    first = client.post(
        "/api/auth/register/admin",
        json=_payload("china_boss", "13800138001", "110101199001011235", 1),
    )
    assert first.status_code == 201, first.text
    assert first.json()["status"] == "APPROVED"
    assert first.json()["department_name"] == "主管部门"

    second = client.post(
        "/api/auth/register/admin",
        json=_payload("teacher_a", "13800138002", "110101199001011236", 3),
    )
    assert second.status_code == 201
    assert second.json()["status"] == "PENDING"
    pending_id = second.json()["id"]

    pending_login = client.post(
        "/api/auth/login",
        json={"username": "teacher_a", "password": "password123"},
    )
    assert pending_login.status_code == 403

    def as_boss():
        with TestingSession() as db:
            return db.query(User).filter(User.username == "china_boss").one()

    app.dependency_overrides[require_admin] = as_boss
    app.dependency_overrides[current_user] = as_boss

    approved = client.post(f"/api/admin/admin-registrations/{pending_id}/approve")
    assert approved.status_code == 200
    assert approved.json()["status"] == "APPROVED"

    # Privilege remove for peer admin.
    disabled = client.patch(
        f"/api/admin/admins/{pending_id}/privilege",
        json={"is_active": False},
    )
    assert disabled.status_code == 200
    assert disabled.json()["is_active"] is False

    # Department create by supervisory.
    created_dept = client.post(
        "/api/admin/departments",
        json={"code": "RESEARCH", "name": "教研部门", "sort_order": 10},
    )
    assert created_dept.status_code == 201

    engine.dispose()


def test_non_supervisory_cannot_review():
    app, TestingSession, engine = _setup()
    client = TestClient(app)

    client.post(
        "/api/auth/register/admin",
        json=_payload("boss", "13900139000", "110101199001011200", 1),
    )

    def as_boss():
        with TestingSession() as db:
            return db.query(User).filter(User.username == "boss").one()

    app.dependency_overrides[require_admin] = as_boss
    app.dependency_overrides[current_user] = as_boss

    created = client.post(
        "/api/admin/admins",
        json=_payload("peer", "13900139001", "110101199001011201", 2),
    )
    assert created.status_code == 201

    def as_peer():
        with TestingSession() as db:
            return db.query(User).filter(User.username == "peer").one()

    app.dependency_overrides[require_admin] = as_peer
    app.dependency_overrides[current_user] = as_peer

    listed = client.get("/api/admin/admin-registrations")
    assert listed.status_code == 403

    engine.dispose()

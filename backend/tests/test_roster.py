"""Roster import, student self-registration, and roster-join review."""

from datetime import datetime, timezone
from io import BytesIO

from fastapi import FastAPI
from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import attempt_models, exam_models, practice_models, question_models  # noqa: F401
from app import roster_models, student_signup_models  # noqa: F401
from app.config import settings
from app.db import Base, get_db
from app.models import User
from app.org_models import ClassMember, ClassRoom, Organization, Student
from app.org_routes import router as org_router
from app.roster_models import RosterStudent
from app.roster_routes import router as roster_router
from app.routes import router as auth_router
from app.security import hash_password
from app.student_routes import router as student_router
from app.student_signup_models import StudentSignup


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
        admin = User(
            username="admin1",
            email="admin1@example.com",
            password_hash=hash_password("password123"),
            role="admin",
            org_id=1,
            is_active=True,
        )
        db.add(admin)
        db.flush()
        db.add(ClassRoom(id=1, org_id=1, name="一班", created_by=admin.id))
        db.commit()

    app = FastAPI()
    app.include_router(auth_router, prefix="/api")
    app.include_router(student_router, prefix="/api")
    app.include_router(org_router, prefix="/api")
    app.include_router(roster_router, prefix="/api")

    def override_db():
        with TestingSession() as db:
            yield db

    app.dependency_overrides[get_db] = override_db
    return app, TestingSession, engine


def _admin_headers(client: TestClient) -> dict[str, str]:
    token = client.post(
        "/api/auth/login",
        json={"username": "admin1", "password": "password123"},
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _xlsx_bytes(rows: list[list[object]]) -> bytes:
    wb = Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_roster_import_upsert():
    app, TestingSession, engine = _setup()
    client = TestClient(app)
    headers = _admin_headers(client)

    payload = _xlsx_bytes(
        [
            ["姓名", "身份证", "手机", "班级"],
            ["张三", "110101200001011234", "13800138001", "一班"],
            ["李四", "110101200001011235", "13800138002", "二班"],
        ]
    )
    first = client.post(
        "/api/admin/roster/import",
        headers=headers,
        files={
            "file": (
                "roster.xlsx",
                payload,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert first.status_code == 200, first.text
    assert first.json()["success_rows"] == 2

    again = client.post(
        "/api/admin/roster/import",
        headers=headers,
        files={
            "file": (
                "roster.xlsx",
                _xlsx_bytes(
                    [
                        ["姓名", "身份证", "手机", "班级"],
                        ["张三丰", "110101200001011234", "13800138001", "一班"],
                    ]
                ),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert again.status_code == 200
    assert again.json()["success_rows"] == 1
    with TestingSession() as db:
        row = db.scalar(select(RosterStudent).where(RosterStudent.id_card == "110101200001011234"))
        assert row.real_name == "张三丰"
        assert db.scalars(select(RosterStudent)).all().__len__() == 2

    engine.dispose()


def test_register_auto_pass_then_teacher_joins_roster():
    app, TestingSession, engine = _setup()
    client = TestClient(app)
    headers = _admin_headers(client)

    # No roster required at register time.
    created = client.post(
        "/api/auth/register",
        json={
            "password": "password123",
            "real_name": "王五",
            "phone": "13800138001",
            "id_card": "110101200001011234",
            "class_id": 1,
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["is_active"] is True
    assert body["status"] == "APPROVED"
    signup_id = body["signup_id"]

    ok_login = client.post(
        "/api/auth/login",
        json={"username": "13800138001", "password": "password123"},
    )
    assert ok_login.status_code == 200

    with TestingSession() as db:
        signup = db.get(StudentSignup, signup_id)
        assert signup is not None
        assert signup.auto_approved is True
        assert signup.roster_joined is False
        assert db.scalar(select(RosterStudent).where(RosterStudent.id_card == "110101200001011234")) is None
        student = db.scalar(select(Student).where(Student.id_card == "110101200001011234"))
        assert student is not None
        assert student.status == "APPROVED"
        assert db.scalar(
            select(ClassMember).where(
                ClassMember.user_id == student.user_id, ClassMember.class_id == 1
            )
        )

    pending = client.get("/api/admin/student-registrations?status=PENDING", headers=headers)
    assert pending.status_code == 200
    assert any(row["id"] == signup_id for row in pending.json())

    joined = client.post(
        f"/api/admin/student-registrations/{signup_id}/approve",
        headers=headers,
    )
    assert joined.status_code == 200, joined.text
    assert joined.json()["roster_joined"] is True

    with TestingSession() as db:
        roster = db.scalar(select(RosterStudent).where(RosterStudent.id_card == "110101200001011234"))
        assert roster is not None
        assert roster.real_name == "王五"
        assert roster.class_name == "一班"
        student = db.scalar(select(Student).where(Student.id_card == "110101200001011234"))
        assert roster.claimed_user_id == student.user_id
        signup = db.get(StudentSignup, signup_id)
        assert signup.roster_joined is True

    students = client.get("/api/students", headers=headers)
    assert students.status_code == 200
    assert any(row["id_card"] == "110101200001011234" for row in students.json()["items"])

    engine.dispose()


def test_manual_review_then_join_roster(monkeypatch):
    monkeypatch.setattr(settings, "student_registration_require_review", True)
    app, TestingSession, engine = _setup()
    client = TestClient(app)
    headers = _admin_headers(client)

    pending = client.post(
        "/api/auth/register",
        json={
            "password": "password123",
            "real_name": "赵六",
            "phone": "13800138003",
            "id_card": "110101200001011236",
            "class_id": 1,
        },
    )
    assert pending.status_code == 201, pending.text
    assert pending.json()["is_active"] is False
    assert pending.json()["status"] == "PENDING"
    signup_id = pending.json()["signup_id"]

    pending_login = client.post(
        "/api/auth/login",
        json={"username": "13800138003", "password": "password123"},
    )
    assert pending_login.status_code == 401

    approved = client.post(
        f"/api/admin/student-registrations/{signup_id}/approve",
        headers=headers,
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"
    assert approved.json()["roster_joined"] is True

    ok_login = client.post(
        "/api/auth/login",
        json={"username": "13800138003", "password": "password123"},
    )
    assert ok_login.status_code == 200

    rejected_reg = client.post(
        "/api/auth/register",
        json={
            "password": "password123",
            "real_name": "钱七",
            "phone": "13800138004",
            "id_card": "110101200001011237",
            "class_id": 1,
        },
    )
    assert rejected_reg.status_code == 201
    reject_id = rejected_reg.json()["signup_id"]
    rejected = client.post(
        f"/api/admin/student-registrations/{reject_id}/reject",
        headers=headers,
        json={"reason": "信息不符"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "REJECTED"

    login = client.post(
        "/api/auth/login",
        json={"username": "13800138004", "password": "password123"},
    )
    assert login.status_code == 401

    engine.dispose()


def test_legacy_student_without_id_card_can_complete_register():
    app, TestingSession, engine = _setup()
    client = TestClient(app)
    now = datetime.now(timezone.utc)
    with TestingSession() as db:
        user = User(
            username="13800138009",
            email="13800138009@students.example.com",
            password_hash=hash_password("oldpass123"),
            role="student",
            org_id=1,
            is_active=True,
        )
        db.add(user)
        db.flush()
        db.add(
            Student(
                user_id=user.id,
                student_no="S9001",
                real_name="旧档案",
                phone="13800138009",
                id_card=None,
                class_id=1,
                status="APPROVED",
                created_at=now,
                updated_at=now,
            )
        )
        db.commit()

    created = client.post(
        "/api/auth/register",
        json={
            "password": "password123",
            "real_name": "新姓名",
            "phone": "13800138009",
            "id_card": "110101200001011239",
            "class_id": 1,
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["is_active"] is True

    login = client.post(
        "/api/auth/login",
        json={"username": "13800138009", "password": "password123"},
    )
    assert login.status_code == 200

    with TestingSession() as db:
        student = db.scalar(select(Student).where(Student.phone == "13800138009"))
        assert student.id_card == "110101200001011239"
        assert student.real_name == "新姓名"
        signup = db.scalar(
            select(StudentSignup).where(StudentSignup.id_card == "110101200001011239")
        )
        assert signup is not None
        assert signup.roster_joined is False
        assert signup.status == "APPROVED"

    engine.dispose()


def test_roster_manual_crud_and_filters():
    app, TestingSession, engine = _setup()
    client = TestClient(app)
    headers = _admin_headers(client)

    created = client.post(
        "/api/admin/roster",
        headers=headers,
        json={
            "real_name": "周九",
            "id_card": "110101200001011240",
            "phone": "13800138010",
            "class_name": "三班",
            "school_name": "示例学院",
            "major_name": "软件",
        },
    )
    assert created.status_code == 201, created.text
    roster_id = created.json()["id"]
    assert created.json()["class_name"] == "三班"

    dup = client.post(
        "/api/admin/roster",
        headers=headers,
        json={
            "real_name": "重复",
            "id_card": "110101200001011240",
            "class_name": "三班",
        },
    )
    assert dup.status_code == 409

    classes = client.get("/api/admin/roster/class-names", headers=headers)
    assert classes.status_code == 200
    assert "三班" in classes.json()

    listed = client.get(
        "/api/admin/roster",
        headers=headers,
        params={"class_name": "三班", "claimed": "false"},
    )
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    assert listed.json()["items"][0]["real_name"] == "周九"

    updated = client.patch(
        f"/api/admin/roster/{roster_id}",
        headers=headers,
        json={"real_name": "周九改", "phone": "13800138011"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["real_name"] == "周九改"
    assert updated.json()["phone"] == "13800138011"

    with TestingSession() as db:
        row = db.get(RosterStudent, roster_id)
        assert row is not None
        row.claimed_user_id = 1
        db.commit()

    blocked = client.delete(f"/api/admin/roster/{roster_id}", headers=headers)
    assert blocked.status_code == 409

    with TestingSession() as db:
        row = db.get(RosterStudent, roster_id)
        assert row is not None
        row.claimed_user_id = None
        db.commit()

    deleted = client.delete(f"/api/admin/roster/{roster_id}", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json()["ok"] is True

    empty = client.get("/api/admin/roster", headers=headers, params={"class_name": "三班"})
    assert empty.status_code == 200
    assert empty.json()["total"] == 0

    engine.dispose()


def test_reject_auto_approved_blocks_login():
    app, TestingSession, engine = _setup()
    client = TestClient(app)
    headers = _admin_headers(client)

    created = client.post(
        "/api/auth/register",
        json={
            "password": "password123",
            "real_name": "孙八",
            "phone": "13800138008",
            "id_card": "110101200001011238",
            "class_id": 1,
        },
    )
    assert created.status_code == 201
    signup_id = created.json()["signup_id"]

    rejected = client.post(
        f"/api/admin/student-registrations/{signup_id}/reject",
        headers=headers,
        json={"reason": "信息不符"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "REJECTED"

    login = client.post(
        "/api/auth/login",
        json={"username": "13800138008", "password": "password123"},
    )
    assert login.status_code == 403
    assert "未通过审核" in login.json()["detail"]

    engine.dispose()

"""Class rename and academic/instructor staff assignment."""

from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import attempt_models, exam_models, practice_models, question_models  # noqa: F401
from app import org_models  # noqa: F401
from app.db import Base, get_db
from app.models import Admin, Department, User
from app.org_models import ClassRoom, ClassStaff, Organization, Student
from app.org_routes import router as org_router
from app.routes import router as auth_router
from app.security import hash_password, require_admin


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
        admin = User(
            username="admin1",
            email="admin1@example.com",
            password_hash=hash_password("password123"),
            role="admin",
            org_id=1,
            is_active=True,
        )
        academic = User(
            username="academic1",
            email="academic1@example.com",
            password_hash=hash_password("password123"),
            role="admin",
            org_id=1,
            is_active=True,
        )
        instructor = User(
            username="instructor1",
            email="instructor1@example.com",
            password_hash=hash_password("password123"),
            role="admin",
            org_id=1,
            is_active=True,
        )
        db.add_all([admin, academic, instructor])
        db.flush()
        now = datetime.now(timezone.utc)
        db.add_all(
            [
                Admin(
                    user_id=admin.id,
                    account="admin1",
                    real_name="主管",
                    phone="13800000001",
                    id_card="110101199001011111",
                    department_id=1,
                    status="APPROVED",
                    reviewed_at=now,
                ),
                Admin(
                    user_id=academic.id,
                    account="academic1",
                    real_name="教务甲",
                    phone="13800000002",
                    id_card="110101199001011112",
                    department_id=2,
                    status="APPROVED",
                    reviewed_at=now,
                ),
                Admin(
                    user_id=instructor.id,
                    account="instructor1",
                    real_name="讲师乙",
                    phone="13800000003",
                    id_card="110101199001011113",
                    department_id=3,
                    status="APPROVED",
                    reviewed_at=now,
                ),
            ]
        )
        db.commit()
        admin_id = admin.id
        academic_id = academic.id
        instructor_id = instructor.id

    app = FastAPI()
    app.include_router(auth_router, prefix="/api")
    app.include_router(org_router, prefix="/api")

    def override_db():
        with TestingSession() as db:
            yield db

    def as_admin():
        with TestingSession() as db:
            return db.scalar(select(User).where(User.username == "admin1"))

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[require_admin] = as_admin
    return app, TestingSession, engine, admin_id, academic_id, instructor_id


def test_create_rename_and_assign_class_staff():
    app, TestingSession, engine, _admin_id, academic_id, instructor_id = _setup()
    client = TestClient(app)

    options = client.get("/api/classes/staff-options")
    assert options.status_code == 200, options.text
    codes = {row["department_code"] for row in options.json()}
    assert codes == {"ACADEMIC", "INSTRUCTOR"}

    created = client.post(
        "/api/classes",
        json={
            "name": "CS26-A",
            "academic_user_ids": [academic_id],
            "instructor_user_ids": [instructor_id],
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["name"] == "CS26-A"
    assert body["member_count"] == 0
    assert [s["real_name"] for s in body["academic_staff"]] == ["教务甲"]
    assert [s["real_name"] for s in body["instructor_staff"]] == ["讲师乙"]
    class_id = body["id"]

    renamed = client.patch(
        f"/api/classes/{class_id}",
        json={"name": "CS26-B", "academic_user_ids": [academic_id], "instructor_user_ids": []},
    )
    assert renamed.status_code == 200, renamed.text
    assert renamed.json()["name"] == "CS26-B"
    assert renamed.json()["academic_staff"][0]["user_id"] == academic_id
    assert renamed.json()["instructor_staff"] == []

    with TestingSession() as db:
        room = db.get(ClassRoom, class_id)
        assert room is not None
        assert room.name == "CS26-B"
        roles = {
            (row.user_id, row.role)
            for row in db.scalars(select(ClassStaff).where(ClassStaff.class_id == class_id))
        }
        assert roles == {(academic_id, "ACADEMIC")}

    engine.dispose()


def test_student_school_major_not_taken_from_class():
    app, TestingSession, engine, admin_id, _academic_id, _instructor_id = _setup()
    client = TestClient(app)
    now = datetime.now(timezone.utc)
    with TestingSession() as db:
        room = ClassRoom(
            org_id=1,
            name="一班",
            school_name="旧校名",
            major_name="旧专业",
            created_by=admin_id,
            created_at=now,
        )
        db.add(room)
        db.flush()
        class_id = room.id
        db.commit()

    created = client.post(
        "/api/students",
        json={
            "password": "password123",
            "real_name": "王五",
            "phone": "13800138001",
            "id_card": "110101200001011234",
            "class_id": class_id,
            "school_name": "粤嵌大学",
            "major_name": "嵌入式",
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["class_name"] == "一班"
    assert body["school_name"] == "粤嵌大学"
    assert body["major_name"] == "嵌入式"

    with TestingSession() as db:
        student = db.scalar(select(Student).where(Student.phone == "13800138001"))
        assert student is not None
        assert student.school_name == "粤嵌大学"
        assert student.major_name == "嵌入式"

    engine.dispose()

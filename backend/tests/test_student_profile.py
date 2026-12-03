"""Student registration, profile edit, and class-change approval syncing class_members."""

from datetime import datetime, timezone

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app import attempt_models, exam_models, practice_models, question_models  # noqa: F401
from app import roster_models, student_signup_models  # noqa: F401
from app.class_membership import set_student_class_membership
from app.db import Base, get_db
from app.models import Admin, Department, User
from app.org_models import ClassMember, ClassRoom, Organization, Student
from app.org_routes import router as org_router
from app.roster_models import RosterStudent
from app.roster_routes import router as roster_router
from app.routes import router as auth_router
from app.security import current_user, hash_password, require_admin
from app.student_routes import router as student_router
from app.student_signup_models import StudentSignup


def _setup(*, with_departments: bool = False):
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        db.add(Organization(id=1, name="默认组织"))
        if with_departments:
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
                        code="INSTRUCTOR",
                        name="讲师部门",
                        is_supervisory=False,
                        is_system=True,
                        is_active=True,
                        sort_order=2,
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
        db.add(admin)
        db.flush()
        if with_departments:
            now = datetime.now(timezone.utc)
            db.add(
                Admin(
                    user_id=admin.id,
                    account="admin1",
                    real_name="主管",
                    phone="13800000001",
                    id_card="110101199001011234",
                    department_id=1,
                    status="APPROVED",
                    created_at=now,
                )
            )
            peer = User(
                username="teacher1",
                email="teacher1@example.com",
                password_hash=hash_password("password123"),
                role="admin",
                org_id=1,
                is_active=True,
            )
            db.add(peer)
            db.flush()
            db.add(
                Admin(
                    user_id=peer.id,
                    account="teacher1",
                    real_name="讲师",
                    phone="13800000002",
                    id_card="110101199001011235",
                    department_id=2,
                    status="APPROVED",
                    created_at=now,
                )
            )
        db.add(ClassRoom(id=1, org_id=1, name="一班", created_by=admin.id))
        db.add(ClassRoom(id=2, org_id=1, name="二班", created_by=admin.id))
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


def _register_payload(
    phone: str,
    class_id: int = 1,
    *,
    id_card: str = "110101200001011234",
) -> dict:
    return {
        "password": "password123",
        "real_name": "王五",
        "phone": phone,
        "id_card": id_card,
        "class_id": class_id,
    }


def _seed_roster(
    TestingSession,
    *,
    phone: str,
    class_name: str = "一班",
    id_card: str = "110101200001011234",
) -> None:
    now = datetime.now(timezone.utc)
    with TestingSession() as db:
        db.add(
            RosterStudent(
                org_id=1,
                student_no=None,
                real_name="王五",
                id_card=id_card,
                phone=phone,
                class_name=class_name,
                synced_at=now,
                created_at=now,
                updated_at=now,
            )
        )
        db.commit()


def _register_and_approve(
    client: TestClient,
    TestingSession,
    phone: str,
    class_id: int = 1,
    *,
    id_card: str = "110101200001011234",
    class_name: str = "一班",
) -> None:
    _seed_roster(
        TestingSession,
        phone=phone,
        class_name=class_name,
        id_card=id_card,
    )
    created = client.post(
        "/api/auth/register",
        json=_register_payload(phone, class_id, id_card=id_card),
    )
    assert created.status_code == 201, created.text
    assert created.json()["is_active"] is True
    assert created.json()["status"] == "APPROVED"


def test_student_register_creates_profile_and_membership():
    app, TestingSession, engine = _setup()
    client = TestClient(app)

    classes = client.get("/api/public/classes")
    assert classes.status_code == 200
    assert {item["name"] for item in classes.json()} == {"一班", "二班"}

    _seed_roster(TestingSession, phone="13800138001")
    created = client.post("/api/auth/register", json=_register_payload("13800138001"))
    assert created.status_code == 201, created.text
    assert created.json()["username"] == "13800138001"
    assert created.json()["role"] == "student"
    assert created.json()["is_active"] is True
    assert created.json()["status"] == "APPROVED"

    with TestingSession() as db:
        signup = db.scalar(
            select(StudentSignup).where(StudentSignup.id_card == "110101200001011234")
        )
        assert signup is not None
        assert signup.status == "APPROVED"
        assert signup.auto_approved is True
        student = db.scalar(select(Student).where(Student.id_card == "110101200001011234"))
        assert student is not None
        assert student.real_name == "王五"
        assert student.class_id == 1
        assert student.status == "APPROVED"
        assert student.student_no is None
        member = db.scalar(
            select(ClassMember).where(ClassMember.user_id == student.user_id, ClassMember.class_id == 1)
        )
        assert member is not None

    engine.dispose()


def test_profile_update_and_class_change_approval_syncs_members():
    app, TestingSession, engine = _setup()
    client = TestClient(app)

    _register_and_approve(client, TestingSession, "13800138002", class_id=1, id_card="110101200001011202")

    def as_student():
        with TestingSession() as db:
            return db.scalar(
                select(User)
                .join(Student, Student.user_id == User.id)
                .where(Student.id_card == "110101200001011202")
            )

    def as_admin():
        with TestingSession() as db:
            return db.scalar(select(User).where(User.username == "admin1"))

    app.dependency_overrides[current_user] = as_student

    profile = client.get("/api/student/profile")
    assert profile.status_code == 200
    assert profile.json()["class_name"] == "一班"

    updated = client.patch(
        "/api/student/profile",
        json={"real_name": "王小五", "phone": "13900139002"},
    )
    assert updated.status_code == 200
    assert updated.json()["real_name"] == "王小五"
    assert updated.json()["phone"] == "13900139002"
    with TestingSession() as db:
        user = db.scalar(
            select(User)
            .join(Student, Student.user_id == User.id)
            .where(Student.id_card == "110101200001011202")
        )
        assert user is not None
        assert user.username == "13900139002"

    requested = client.post("/api/student/class-change-requests", json={"to_class_id": 2})
    assert requested.status_code == 201, requested.text
    request_id = requested.json()["id"]
    assert requested.json()["status"] == "PENDING"

    dup = client.post("/api/student/class-change-requests", json={"to_class_id": 2})
    assert dup.status_code == 409

    app.dependency_overrides[current_user] = as_admin
    app.dependency_overrides[require_admin] = as_admin

    listed = client.get("/api/admin/class-change-requests", params={"status": "PENDING"})
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    approved = client.post(f"/api/admin/class-change-requests/{request_id}/approve")
    assert approved.status_code == 200
    assert approved.json()["status"] == "APPROVED"

    with TestingSession() as db:
        student = db.scalar(select(Student).where(Student.id_card == "110101200001011202"))
        assert student.class_id == 2
        members = db.scalars(select(ClassMember).where(ClassMember.user_id == student.user_id)).all()
        assert len(members) == 1
        assert members[0].class_id == 2

    app.dependency_overrides[current_user] = as_student
    after = client.get("/api/student/profile")
    assert after.json()["class_id"] == 2
    assert after.json()["class_name"] == "二班"
    assert after.json()["pending_class_change"] is None

    engine.dispose()


def test_reject_class_change_keeps_membership():
    app, TestingSession, engine = _setup()
    client = TestClient(app)

    _register_and_approve(
        client,
        TestingSession,
        "13800138003",
        class_id=1,
        id_card="110101200001011203",
    )

    def as_student():
        with TestingSession() as db:
            return db.scalar(
                select(User)
                .join(Student, Student.user_id == User.id)
                .where(Student.id_card == "110101200001011203")
            )

    def as_admin():
        with TestingSession() as db:
            return db.scalar(select(User).where(User.username == "admin1"))

    app.dependency_overrides[current_user] = as_student
    requested = client.post("/api/student/class-change-requests", json={"to_class_id": 2})
    request_id = requested.json()["id"]

    app.dependency_overrides[current_user] = as_admin
    app.dependency_overrides[require_admin] = as_admin
    rejected = client.post(
        f"/api/admin/class-change-requests/{request_id}/reject",
        json={"reason": "名额已满"},
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "REJECTED"
    assert rejected.json()["reject_reason"] == "名额已满"

    with TestingSession() as db:
        student = db.scalar(select(Student).where(Student.id_card == "110101200001011203"))
        assert student.class_id == 1
        member = db.scalar(select(ClassMember).where(ClassMember.user_id == student.user_id))
        assert member.class_id == 1

    engine.dispose()


def test_admin_student_list_filters_by_class():
    app, TestingSession, engine = _setup()
    client = TestClient(app)

    _register_and_approve(
        client,
        TestingSession,
        "13800138100",
        class_id=1,
        id_card="110101200001011210",
        class_name="一班",
    )
    _register_and_approve(
        client,
        TestingSession,
        "13800138101",
        class_id=2,
        id_card="110101200001011211",
        class_name="二班",
    )

    def as_admin():
        with TestingSession() as db:
            return db.scalar(select(User).where(User.username == "admin1"))

    app.dependency_overrides[current_user] = as_admin
    app.dependency_overrides[require_admin] = as_admin

    all_students = client.get("/api/students")
    assert all_students.status_code == 200
    assert all_students.json()["total"] >= 2
    assert len(all_students.json()["items"]) >= 2

    class1 = client.get("/api/students", params={"class_id": 1})
    assert class1.status_code == 200
    assert {row["id_card"] for row in class1.json()["items"]} == {"110101200001011210"}

    searched = client.get("/api/students", params={"keyword": "110101200001011211"})
    assert searched.status_code == 200
    assert searched.json()["items"][0]["real_name"] == "王五"
    assert searched.json()["items"][0]["class_name"] == "二班"

    paged = client.get("/api/students", params={"page": 1, "page_size": 1})
    assert paged.status_code == 200
    assert paged.json()["page_size"] == 1
    assert len(paged.json()["items"]) == 1
    assert paged.json()["total"] >= 2

    engine.dispose()


def test_set_student_class_membership_is_exclusive():
    app, TestingSession, engine = _setup()
    with TestingSession() as db:
        user = User(
            username="legacy",
            email="legacy@example.com",
            password_hash=hash_password("password123"),
            role="student",
            org_id=1,
            is_active=True,
        )
        db.add(user)
        db.flush()
        now = datetime.now(timezone.utc)
        db.add(
            Student(
                user_id=user.id,
                student_no="legacy",
                real_name="旧生",
                phone="13700137000",
                class_id=1,
                created_at=now,
                updated_at=now,
            )
        )
        db.add(ClassMember(class_id=1, user_id=user.id, created_at=now))
        db.add(ClassMember(class_id=2, user_id=user.id, created_at=now))
        db.commit()
        user_id = user.id

        set_student_class_membership(db, user_id=user_id, class_id=2)
        db.commit()
        members = db.scalars(select(ClassMember).where(ClassMember.user_id == user_id)).all()
        assert len(members) == 1
        assert members[0].class_id == 2

    engine.dispose()


def test_any_admin_can_crud_student_accounts():
    app, TestingSession, engine = _setup(with_departments=True)
    client = TestClient(app)

    def as_peer():
        with TestingSession() as db:
            return db.scalar(select(User).where(User.username == "teacher1"))

    def as_boss():
        with TestingSession() as db:
            return db.scalar(select(User).where(User.username == "admin1"))

    # Instructor (peer) creates a student.
    app.dependency_overrides[current_user] = as_peer
    app.dependency_overrides[require_admin] = as_peer
    created = client.post(
        "/api/students",
        json={
            "password": "password123",
            "real_name": "赵六",
            "phone": "13800138010",
            "id_card": "110101200001018810",
            "class_id": 1,
            "is_active": True,
        },
    )
    assert created.status_code == 201, created.text
    student_id = created.json()["id"]
    assert created.json()["username"] == "13800138010"
    assert created.json()["real_name"] == "赵六"
    assert created.json()["class_name"] == "一班"

    # Supervisory admin can update class / phone / active.
    app.dependency_overrides[current_user] = as_boss
    app.dependency_overrides[require_admin] = as_boss
    updated = client.patch(
        f"/api/students/{student_id}",
        json={
            "real_name": "赵小六",
            "phone": "13900139010",
            "id_card": "110101200001018810",
            "class_id": 2,
            "is_active": False,
        },
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["real_name"] == "赵小六"
    assert updated.json()["class_id"] == 2
    assert updated.json()["is_active"] is False
    assert updated.json()["username"] == "13900139010"

    with TestingSession() as db:
        member = db.scalar(select(ClassMember).where(ClassMember.user_id == student_id))
        assert member is not None and member.class_id == 2
        user = db.get(User, student_id)
        assert user is not None and user.username == "13900139010"

    # Instructor can delete.
    app.dependency_overrides[current_user] = as_peer
    app.dependency_overrides[require_admin] = as_peer
    deleted = client.delete(f"/api/students/{student_id}")
    assert deleted.status_code == 204, deleted.text

    with TestingSession() as db:
        assert db.get(User, student_id) is None
        assert db.scalar(select(Student).where(Student.user_id == student_id)) is None
        assert db.scalar(select(ClassMember).where(ClassMember.user_id == student_id)) is None

    missing = client.delete(f"/api/students/{student_id}")
    assert missing.status_code == 404

    engine.dispose()

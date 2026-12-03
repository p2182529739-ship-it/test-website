"""Score export uses id card / class / phone / real name — not login username."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.attempt_models import ExamAttempt
from app.db import Base
from app.exam_models import Exam, ExamParticipant
from app.models import User
from app.org_models import ClassRoom, Organization, Student
from app.score_export_routes import HEADERS, build_score_rows
from app.security import hash_password


def test_score_export_rows_lead_with_id_card_class_phone_and_real_name():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    Session = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    now = datetime.now(timezone.utc)

    with Session() as db:
        db.add(Organization(id=1, name="org"))
        admin = User(
            username="admin",
            email="a@e.com",
            password_hash=hash_password("password123"),
            role="admin",
            org_id=1,
        )
        # Login username is phone — export must not put this in 姓名.
        student_user = User(
            username="13800138000",
            email="13800138000@students.example.com",
            password_hash=hash_password("password123"),
            role="student",
            org_id=1,
        )
        db.add_all([admin, student_user])
        db.flush()
        room = ClassRoom(
            org_id=1,
            name="一班",
            school_name="测试大学",
            major_name="计科",
            created_by=admin.id,
        )
        db.add(room)
        db.flush()
        db.add(
            Student(
                user_id=student_user.id,
                student_no=None,
                real_name="张三",
                phone="13800138000",
                id_card="110101200001011234",
                class_id=room.id,
                school_name="测试大学",
                major_name="计科",
            )
        )
        exam = Exam(
            title="导出身份测试",
            duration_minutes=60,
            status="PUBLISHED",
            org_id=1,
            starts_at=now - timedelta(hours=2),
            ends_at=now + timedelta(hours=1),
            created_by=admin.id,
        )
        db.add(exam)
        db.flush()
        db.add(
            ExamParticipant(
                exam_id=exam.id, user_id=student_user.id, class_id=room.id
            )
        )
        db.add(
            ExamAttempt(
                exam_id=exam.id,
                user_id=student_user.id,
                status="SUBMITTED",
                started_at=now - timedelta(hours=1),
                submitted_at=now - timedelta(minutes=10),
                total_score=80,
                max_score=100,
            )
        )
        db.commit()

        exam = db.get(Exam, exam.id)
        assert HEADERS[:4] == ["身份证号", "班级", "手机号", "姓名"]
        rows = build_score_rows(db, exam, class_id=None)
        assert len(rows) == 1
        row = rows[0]
        assert row["身份证号"] == "110101200001011234"
        assert row["班级"] == "一班"
        assert row["手机号"] == "13800138000"
        assert row["姓名"] == "张三"
        assert row["姓名"] != row["手机号"]
        assert "学号" not in row

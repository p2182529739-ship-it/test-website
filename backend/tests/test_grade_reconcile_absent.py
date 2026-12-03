"""Roster reconcile: ABSENT (not 0) for participants who never started."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.attempt_models import ExamAttempt
from app.db import Base
from app.exam_models import Exam, ExamParticipant, ExamQuestion
from app.grade_models import StudentExamGrade
from app.grade_reconcile import reconcile_exam_grades
from app.models import User
from app.org_models import ClassRoom, Organization, Student
from app.question_models import Question
from app.security import hash_password


def _setup():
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
        s1 = User(
            username="SEED_A1",
            email="a1@e.com",
            password_hash=hash_password("password123"),
            role="student",
            org_id=1,
        )
        s2 = User(
            username="SEED_A2",
            email="a2@e.com",
            password_hash=hash_password("password123"),
            role="student",
            org_id=1,
        )
        db.add_all([admin, s1, s2])
        db.flush()
        room = ClassRoom(
            org_id=1,
            name="对账班",
            school_name="测试大学",
            major_name="计科",
            created_by=admin.id,
        )
        db.add(room)
        db.flush()
        db.add_all(
            [
                Student(
                    user_id=s1.id,
                    student_no="SEED_A1",
                    real_name="已考同学",
                    phone="13900000011",
                    class_id=room.id,
                    school_name="测试大学",
                    major_name="计科",
                ),
                Student(
                    user_id=s2.id,
                    student_no="SEED_A2",
                    real_name="缺考同学",
                    phone="13900000012",
                    class_id=room.id,
                    school_name="测试大学",
                    major_name="计科",
                ),
            ]
        )
        q = Question(
            question_code="RC-TF-1",
            type="TRUE_FALSE",
            title="t",
            content="c",
            difficulty="EASY",
            answer=True,
            created_by=admin.id,
        )
        db.add(q)
        db.flush()
        exam = Exam(
            title="对账考试",
            duration_minutes=60,
            status="PUBLISHED",
            org_id=1,
            starts_at=now - timedelta(hours=3),
            ends_at=now - timedelta(minutes=5),
            scores_published=False,
            created_by=admin.id,
        )
        db.add(exam)
        db.flush()
        link = ExamQuestion(exam_id=exam.id, question_id=q.id, position=1, score=10)
        db.add(link)
        db.add_all(
            [
                ExamParticipant(exam_id=exam.id, user_id=s1.id, class_id=room.id),
                ExamParticipant(exam_id=exam.id, user_id=s2.id, class_id=room.id),
            ]
        )
        attempt = ExamAttempt(
            exam_id=exam.id,
            user_id=s1.id,
            status="SUBMITTED",
            started_at=now - timedelta(hours=2),
            submitted_at=now - timedelta(hours=1),
            total_score=10,
            max_score=10,
        )
        db.add(attempt)
        db.commit()
        ids = {
            "exam_id": exam.id,
            "s1": s1.id,
            "s2": s2.id,
            "attempt_id": attempt.id,
        }
    return Session, ids


def test_reconcile_marks_absent_without_zero_score():
    Session, ids = _setup()
    with Session() as db:
        exam = db.get(Exam, ids["exam_id"])
        result = reconcile_exam_grades(db, exam, force=True)
        db.commit()

        assert result.participants == 2
        assert result.marked_absent == 1

        present = db.scalar(
            select(StudentExamGrade).where(
                StudentExamGrade.user_id == ids["s1"],
                StudentExamGrade.exam_id == ids["exam_id"],
            )
        )
        absent = db.scalar(
            select(StudentExamGrade).where(
                StudentExamGrade.user_id == ids["s2"],
                StudentExamGrade.exam_id == ids["exam_id"],
            )
        )
        assert present is not None
        assert present.total_score == 10
        assert present.scoring_status in ("GRADED", "PENDING_GRADE", "PUBLISHED")

        assert absent is not None
        assert absent.attempt_id is None
        assert absent.total_score is None  # must NOT be 0
        assert absent.attempt_status == "ABSENT"
        assert absent.scoring_status == "ABSENT"
        assert absent.remark == "未考试"


def test_reconcile_skips_when_already_done():
    Session, ids = _setup()
    with Session() as db:
        exam = db.get(Exam, ids["exam_id"])
        first = reconcile_exam_grades(db, exam, force=True)
        db.commit()
        assert first.skipped is False

        exam = db.get(Exam, ids["exam_id"])
        second = reconcile_exam_grades(db, exam, force=False)
        assert second.skipped is True

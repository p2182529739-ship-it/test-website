"""Exam/class grade export workbook includes roster + paper sheets."""

from datetime import datetime, timedelta, timezone

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.attempt_models import AttemptAnswer, ExamAttempt
from app.db import Base
from app.exam_models import Exam, ExamParticipant, ExamQuestion, ExamQuestionSnapshot
from app.grade_export import build_grade_export_workbook
from app.grade_reconcile import reconcile_exam_grades
from app.models import User
from app.org_models import ClassRoom, Organization, Student
from app.question_models import Question
from app.security import hash_password


def test_export_workbook_has_summary_detail_paper():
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
            username="E1",
            email="e1@e.com",
            password_hash=hash_password("password123"),
            role="student",
            org_id=1,
        )
        s2 = User(
            username="E2",
            email="e2@e.com",
            password_hash=hash_password("password123"),
            role="student",
            org_id=1,
        )
        db.add_all([admin, s1, s2])
        db.flush()
        room = ClassRoom(
            org_id=1,
            name="导出班",
            school_name="导出大学",
            major_name="计科",
            created_by=admin.id,
        )
        db.add(room)
        db.flush()
        db.add_all(
            [
                Student(
                    user_id=s1.id,
                    student_no="E1",
                    real_name="甲",
                    phone="13900000101",
                    id_card="110101200001011234",
                    class_id=room.id,
                    school_name="导出大学",
                    major_name="计科",
                ),
                Student(
                    user_id=s2.id,
                    student_no="E2",
                    real_name="乙",
                    phone="13900000102",
                    id_card="110101200001015678",
                    class_id=room.id,
                    school_name="导出大学",
                    major_name="计科",
                )
            ]
        )
        q = Question(
            question_code="EX-TF-1",
            type="TRUE_FALSE",
            title="导出题",
            content="题干内容",
            difficulty="EASY",
            answer=True,
            created_by=admin.id,
        )
        db.add(q)
        db.flush()
        exam = Exam(
            title="导出考试",
            duration_minutes=60,
            status="PUBLISHED",
            org_id=1,
            starts_at=now - timedelta(hours=2),
            ends_at=now - timedelta(minutes=1),
            scores_published=True,
            created_by=admin.id,
        )
        db.add(exam)
        db.flush()
        link = ExamQuestion(exam_id=exam.id, question_id=q.id, position=1, score=10)
        db.add(link)
        db.flush()
        db.add(
            ExamQuestionSnapshot(
                exam_question_id=link.id,
                question_code=q.question_code,
                type=q.type,
                title=q.title,
                content=q.content,
                difficulty=q.difficulty,
                answer=q.answer,
                explanation=None,
                programming=None,
                qa_rubrics=None,
            )
        )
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
            started_at=now - timedelta(hours=1),
            submitted_at=now - timedelta(minutes=30),
            total_score=10,
            max_score=10,
        )
        db.add(attempt)
        db.flush()
        db.add(
            AttemptAnswer(
                attempt_id=attempt.id,
                exam_question_id=link.id,
                answer=True,
                earned_score=10,
                is_correct=True,
            )
        )
        db.commit()

        exam = db.get(Exam, exam.id)
        reconcile_exam_grades(db, exam, force=True)
        db.commit()

        exam = db.get(Exam, exam.id)
        wb, count = build_grade_export_workbook(db, exam, class_id=room.id)
        assert count == 2
        assert wb.sheetnames == ["成绩汇总", "答卷明细", "试卷结构"]
        summary = list(wb["成绩汇总"].iter_rows(values_only=True))
        assert summary[0][:4] == ("身份证号", "班级", "手机号", "姓名")
        # one present + one absent
        body = summary[1:]
        assert len(body) == 2
        # cols: 身份证号, 班级, 手机号, 姓名, 学号, 学校, 专业, 考试名称, 成绩, 满分, 状态
        by_no = {row[4]: row for row in body}
        assert by_no["E1"][0] == "110101200001011234"
        assert by_no["E1"][1] == "导出班"
        assert by_no["E1"][2] == "13900000101"
        assert by_no["E1"][3] == "甲"
        assert by_no["E1"][8] == 10
        assert by_no["E2"][3] == "乙"
        assert by_no["E2"][8] in ("", None)
        assert by_no["E2"][10] == "未考试"

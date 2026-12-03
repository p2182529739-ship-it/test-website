#!/usr/bin/env python3
"""Seed 60 demo students + 4 exams with virtual grades for grade-management QA.

Idempotent: skips if student_no SEED60_001 already exists.
Password for all seeded students: 12345678
"""

from __future__ import annotations

import random
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Allow `python scripts/seed_grade_demo.py` from backend/
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import select

from app.class_membership import set_student_class_membership
from app.db import SessionLocal
from app.attempt_models import AttemptAnswer, ExamAttempt
from app.exam_models import Exam, ExamParticipant, ExamQuestion, ExamQuestionSnapshot
from app.grade_projection import upsert_student_exam_grade
from app.models import User
from app.org_models import ClassRoom, Student
from app.question_models import Question
from app.security import hash_password

PASSWORD = "12345678"
SEED_PREFIX = "SEED60_"

SURNAMES = list("赵钱孙李周吴郑王冯陈褚卫蒋沈韩杨朱秦尤许何吕施张孔曹严华金魏陶姜")
GIVEN = [
    "浩然", "子轩", "雨桐", "思远", "嘉怡", "欣怡", "俊杰", "一诺", "诗涵", "明轩",
    "梓涵", "宇航", "若曦", "婉清", "博文", "天佑", "雅琴", "晨曦", "可馨", "昊天",
    "语嫣", "文博", "清妍", "志强", "梦瑶", "立轩", "书瑶", "景行", "沐阳", "晓彤",
]

# Primary + sibling classes so school / major filters are demonstrable.
# 60 students: 40 + 12 + 8.
CLASS_SPECS = [
    ("成绩测试班", "华东测试大学", "计算机科学与技术", 40),
    ("软件工程试点班", "华东测试大学", "软件工程", 12),
    ("计科实验班", "南方工学院", "计算机科学与技术", 8),
]

EXAM_SPECS = [
    ("成绩演示·期中客观卷", 100),
    ("成绩演示·阶段测验 A", 80),
    ("成绩演示·阶段测验 B", 80),
    ("成绩演示·综合模拟卷", 100),
]


def _chinese_name(rng: random.Random) -> str:
    return rng.choice(SURNAMES) + rng.choice(GIVEN)


def _ensure_questions(db, admin_id: int) -> list[Question]:
    codes = [f"SEED-TF-{i:02d}" for i in range(1, 11)]
    existing = {
        q.question_code: q
        for q in db.scalars(select(Question).where(Question.question_code.in_(codes))).all()
    }
    out: list[Question] = []
    for i, code in enumerate(codes, start=1):
        q = existing.get(code)
        if q is None:
            answer = bool(i % 2)
            q = Question(
                question_code=code,
                type="TRUE_FALSE",
                title=f"演示判断题 {i}",
                content=f"演示题干 {i}：本命题为{'正确' if answer else '错误'}。",
                difficulty="EASY",
                answer=answer,
                explanation="演示用题",
                created_by=admin_id,
            )
            db.add(q)
            db.flush()
        out.append(q)
    return out


def main() -> None:
    rng = random.Random(20261125)
    now = datetime.now(timezone.utc)

    with SessionLocal() as db:
        existing = db.scalar(
            select(Student).where(Student.student_no == f"{SEED_PREFIX}001")
        )
        if existing is not None:
            print("Seed already present (SEED60_001). Aborting without changes.")
            return

        admin = db.scalar(select(User).where(User.role == "admin", User.is_active.is_(True)))
        if admin is None:
            raise SystemExit("No active admin user found")

        org_id = admin.org_id
        password_digest = hash_password(PASSWORD)

        # Classes
        primary: ClassRoom | None = None
        assignments: list[ClassRoom] = []
        for name, school, major, count in CLASS_SPECS:
            room = db.scalar(
                select(ClassRoom).where(ClassRoom.org_id == org_id, ClassRoom.name == name)
            )
            if room is None:
                room = ClassRoom(
                    org_id=org_id,
                    name=name,
                    school_name=school,
                    major_name=major,
                    created_by=admin.id,
                )
                db.add(room)
                db.flush()
            else:
                room.school_name = school
                room.major_name = major
            if primary is None:
                primary = room
            assignments.extend([room] * count)
        db.flush()
        assert primary is not None
        rng.shuffle(assignments)

        students: list[tuple[User, Student, ClassRoom]] = []
        used_names: set[str] = set()
        for i in range(1, 61):
            student_no = f"{SEED_PREFIX}{i:03d}"
            phone = f"139{i:08d}"
            name = _chinese_name(rng)
            while name in used_names:
                name = _chinese_name(rng)
            used_names.add(name)
            classroom = assignments[i - 1]

            user = User(
                username=phone,
                email=f"{phone}@students.example.com",
                password_hash=password_digest,
                role="student",
                org_id=org_id,
                is_active=True,
            )
            db.add(user)
            db.flush()
            profile = Student(
                user_id=user.id,
                student_no=student_no,
                real_name=name,
                phone=phone,
                id_card=f"110101200001{i:06d}",
                class_id=classroom.id,
            )
            db.add(profile)
            set_student_class_membership(db, user_id=user.id, class_id=classroom.id)
            students.append((user, profile, classroom))

        db.flush()
        questions = _ensure_questions(db, admin.id)

        exams: list[Exam] = []
        for idx, (title, max_score) in enumerate(EXAM_SPECS):
            exam = Exam(
                title=title,
                description="成绩管理演示试卷（种子数据）",
                duration_minutes=60,
                status="PUBLISHED",
                org_id=org_id,
                starts_at=now - timedelta(days=14 - idx),
                ends_at=now - timedelta(days=7 - idx),
                scores_published=True,
                created_by=admin.id,
            )
            db.add(exam)
            db.flush()

            # 5 TF questions × equal share of max_score
            per = max_score // 5
            links: list[ExamQuestion] = []
            picked = questions[idx : idx + 5]
            if len(picked) < 5:
                picked = questions[:5]
            for pos, q in enumerate(picked, start=1):
                link = ExamQuestion(
                    exam_id=exam.id,
                    question_id=q.id,
                    position=pos,
                    score=per if pos < 5 else max_score - per * 4,
                )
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
                        explanation=q.explanation,
                        programming=None,
                        qa_rubrics=None,
                    )
                )
                links.append(link)

            for user, _profile, classroom in students:
                db.add(
                    ExamParticipant(
                        exam_id=exam.id,
                        user_id=user.id,
                        class_id=classroom.id,
                    )
                )

            # Virtual submitted attempts with varied scores
            for user, profile, classroom in students:
                # Deterministic-ish score bands
                band = (user.id + idx * 7) % 5
                correct_count = [2, 3, 3, 4, 5][band]
                total = 0
                attempt = ExamAttempt(
                    exam_id=exam.id,
                    user_id=user.id,
                    status="SUBMITTED",
                    started_at=now - timedelta(days=10 - idx, hours=2),
                    submitted_at=now - timedelta(days=10 - idx, hours=1),
                    total_score=0,
                    max_score=max_score,
                )
                db.add(attempt)
                db.flush()

                for pos, link in enumerate(links):
                    snap_q = next(q for q in questions if q.id == link.question_id)
                    expected = bool(snap_q.answer)
                    correct = pos < correct_count
                    answer = expected if correct else (not expected)
                    earned = link.score if correct else 0
                    total += earned
                    db.add(
                        AttemptAnswer(
                            attempt_id=attempt.id,
                            exam_question_id=link.id,
                            answer=answer,
                            earned_score=earned,
                            is_correct=correct,
                        )
                    )
                attempt.total_score = total
                db.flush()
                upsert_student_exam_grade(db, attempt)

            exams.append(exam)

        db.commit()
        print(
            f"Seeded {len(students)} students, {len(exams)} exams, "
            f"password={PASSWORD}. Primary class id={primary.id} ({primary.name})."
        )
        print(
            "Class split: 成绩测试班=40, 软件工程试点班=12, 计科实验班=8 "
            "(same org; school/major filters demo)."
        )


if __name__ == "__main__":
    main()

"""Sync student_signups into users/students; teacher later joins roster."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from .class_membership import set_student_class_membership
from .models import User
from .org_models import ClassRoom, Student
from .roster_models import RosterStudent
from .student_signup_models import StudentSignup


def sync_signup_to_student(
    db: Session,
    signup: StudentSignup,
    *,
    reviewer: User | None = None,
    auto: bool = False,
) -> User:
    """Create/activate login account + students row. Does not touch roster."""
    if signup.status == "REJECTED":
        raise HTTPException(status_code=409, detail="该注册申请已驳回")
    if signup.status == "APPROVED" and signup.user_id is not None:
        user = db.get(User, signup.user_id)
        if user is None:
            raise HTTPException(status_code=409, detail="注册申请已通过但账号缺失")
        return user

    classroom = db.get(ClassRoom, signup.class_id)
    if classroom is None or classroom.org_id != signup.org_id:
        raise HTTPException(status_code=422, detail="班级不存在")

    phone = signup.phone
    email = f"{phone}@students.example.com"
    now = datetime.now(timezone.utc)

    user: User | None = None
    if signup.user_id is not None:
        user = db.get(User, signup.user_id)

    if user is None:
        if db.scalar(select(User).where(or_(User.username == phone, User.email == email))):
            raise HTTPException(status_code=409, detail="手机号已被注册为登录账号")
        if db.scalar(
            select(Student).where(or_(Student.phone == phone, Student.id_card == signup.id_card))
        ):
            raise HTTPException(status_code=409, detail="手机号或身份证号已被注册")

        user = User(
            username=phone,
            email=email,
            password_hash=signup.password_hash,
            role="student",
            org_id=signup.org_id,
            is_active=True,
        )
        db.add(user)
        db.flush()
        db.add(
            Student(
                user_id=user.id,
                student_no=None,
                real_name=signup.real_name,
                phone=phone,
                id_card=signup.id_card,
                class_id=classroom.id,
                status="APPROVED",
                reviewed_by=reviewer.id if reviewer else None,
                reviewed_at=now,
                created_at=now,
                updated_at=now,
            )
        )
    else:
        student = db.scalar(select(Student).where(Student.user_id == user.id))
        if student is None:
            raise HTTPException(status_code=409, detail="账号缺少学生档案")
        user.is_active = True
        user.username = phone
        user.email = email
        user.password_hash = signup.password_hash
        student.real_name = signup.real_name
        student.phone = phone
        student.id_card = signup.id_card
        student.class_id = classroom.id
        student.status = "APPROVED"
        student.reviewed_by = reviewer.id if reviewer else student.reviewed_by
        student.reviewed_at = now
        student.reject_reason = None
        student.updated_at = now

    set_student_class_membership(db, user_id=user.id, class_id=classroom.id)

    signup.status = "APPROVED"
    signup.user_id = user.id
    signup.auto_approved = bool(auto)
    signup.reviewed_by = reviewer.id if reviewer else None
    signup.reviewed_at = now
    signup.reject_reason = None
    signup.updated_at = now
    return user


def join_signup_to_roster(
    db: Session,
    signup: StudentSignup,
    *,
    reviewer: User | None = None,
) -> StudentSignup:
    """Ensure account exists, then create/claim roster row for this signup."""
    if signup.status == "REJECTED":
        raise HTTPException(status_code=409, detail="该注册申请已驳回")

    user = sync_signup_to_student(db, signup, reviewer=reviewer, auto=False)
    if signup.roster_joined:
        return signup

    classroom = db.get(ClassRoom, signup.class_id)
    if classroom is None or classroom.org_id != signup.org_id:
        raise HTTPException(status_code=422, detail="班级不存在")

    now = datetime.now(timezone.utc)
    roster = db.scalar(
        select(RosterStudent).where(
            RosterStudent.org_id == signup.org_id,
            RosterStudent.id_card == signup.id_card,
        )
    )
    student = db.scalar(select(Student).where(Student.user_id == user.id))
    if roster is None:
        roster = RosterStudent(
            org_id=signup.org_id,
            student_no=None,
            real_name=signup.real_name,
            id_card=signup.id_card,
            phone=signup.phone,
            school_name=student.school_name if student else None,
            major_name=student.major_name if student else None,
            class_name=classroom.name,
            claimed_user_id=user.id,
            synced_at=now,
            created_at=now,
            updated_at=now,
        )
        db.add(roster)
    else:
        if roster.claimed_user_id is not None and roster.claimed_user_id != user.id:
            raise HTTPException(status_code=409, detail="该身份证号已被其他账号占用")
        roster.real_name = signup.real_name
        roster.phone = signup.phone
        roster.class_name = classroom.name
        if student is not None:
            if not student.school_name and roster.school_name:
                student.school_name = roster.school_name
            if not student.major_name and roster.major_name:
                student.major_name = roster.major_name
            if student.school_name:
                roster.school_name = student.school_name
            if student.major_name:
                roster.major_name = student.major_name
        roster.claimed_user_id = user.id
        roster.updated_at = now

    signup.roster_joined = True
    signup.reviewed_by = reviewer.id if reviewer else signup.reviewed_by
    signup.reviewed_at = now
    signup.updated_at = now
    return signup

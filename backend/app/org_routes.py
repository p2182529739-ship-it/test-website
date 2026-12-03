"""Organization class and student roster APIs."""
from __future__ import annotations

from datetime import datetime, timezone
import re

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .attempt_models import ExamAttempt
from .class_membership import set_student_class_membership
from .db import get_db
from .models import Admin, Department, User
from .org_models import ClassChangeRequest, ClassMember, ClassRoom, ClassStaff, Student
from .practice_models import PracticeSession
from .security import hash_password, require_admin

router = APIRouter(tags=["organization"])

CLASS_STAFF_ROLES = {"ACADEMIC", "INSTRUCTOR"}


class ClassStaffOut(BaseModel):
    user_id: int
    account: str
    real_name: str
    role: str
    department_name: str | None = None


class ClassStaffOptionOut(BaseModel):
    user_id: int
    account: str
    real_name: str
    department_code: str
    department_name: str


class ClassIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=255)
    academic_user_ids: list[int] = Field(default_factory=list, max_length=50)
    instructor_user_ids: list[int] = Field(default_factory=list, max_length=50)


class ClassUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=255)
    academic_user_ids: list[int] | None = Field(default=None, max_length=50)
    instructor_user_ids: list[int] | None = Field(default=None, max_length=50)


class ClassOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    org_id: int
    name: str
    created_by: int
    created_at: datetime
    member_count: int = 0
    academic_staff: list[ClassStaffOut] = Field(default_factory=list)
    instructor_staff: list[ClassStaffOut] = Field(default_factory=list)


class ClassMemberIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    user_ids: list[int] = Field(min_length=1, max_length=500)


class StudentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    username: str
    email: str
    role: str
    org_id: int
    is_active: bool
    real_name: str | None = None
    phone: str | None = None
    id_card: str | None = None
    student_no: str | None = None
    class_id: int | None = None
    class_name: str | None = None
    school_name: str | None = None
    major_name: str | None = None


class StudentPageOut(BaseModel):
    items: list[StudentOut]
    total: int
    page: int
    page_size: int


def _normalize_id_card(value: str | None) -> str | None:
    if value is None:
        return None
    card = value.strip().upper()
    if not card:
        return None
    if not re.fullmatch(r"\d{15}|\d{17}[\dX]", card):
        raise ValueError("身份证号须为 15 或 18 位")
    return card


class StudentCreateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    password: str = Field(min_length=8, max_length=128)
    real_name: str = Field(min_length=2, max_length=50)
    phone: str = Field(min_length=11, max_length=20)
    id_card: str = Field(min_length=15, max_length=32)
    class_id: int = Field(gt=0)
    school_name: str | None = Field(default=None, max_length=120)
    major_name: str | None = Field(default=None, max_length=120)
    is_active: bool = True

    @field_validator("id_card")
    @classmethod
    def validate_id_card(cls, value: str) -> str:
        card = _normalize_id_card(value)
        if card is None:
            raise ValueError("身份证号不能为空")
        return card

    @field_validator("real_name")
    @classmethod
    def strip_name(cls, value: str) -> str:
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("姓名不能为空")
        return trimmed

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        phone = value.strip()
        if not re.fullmatch(r"1\d{10}", phone):
            raise ValueError("手机号须为 11 位中国大陆号码")
        return phone


class StudentUpdateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    real_name: str | None = Field(default=None, min_length=2, max_length=50)
    phone: str | None = Field(default=None, min_length=11, max_length=20)
    id_card: str | None = Field(default=None, max_length=32)
    class_id: int | None = Field(default=None, gt=0)
    school_name: str | None = Field(default=None, max_length=120)
    major_name: str | None = Field(default=None, max_length=120)
    password: str | None = Field(default=None, min_length=8, max_length=128)
    is_active: bool | None = None

    @field_validator("id_card")
    @classmethod
    def validate_id_card(cls, value: str | None) -> str | None:
        return _normalize_id_card(value)

    @field_validator("real_name")
    @classmethod
    def strip_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        trimmed = value.strip()
        if not trimmed:
            raise ValueError("姓名不能为空")
        return trimmed

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        phone = value.strip()
        if not re.fullmatch(r"1\d{10}", phone):
            raise ValueError("手机号须为 11 位中国大陆号码")
        return phone


def _require_org_class(db: Session, *, class_id: int, org_id: int) -> ClassRoom:
    classroom = db.get(ClassRoom, class_id)
    if classroom is None or classroom.org_id != org_id:
        raise HTTPException(status_code=422, detail="班级不存在")
    return classroom


def _student_out(db: Session, user: User) -> dict:
    profile = db.scalar(select(Student).where(Student.user_id == user.id))
    class_name = None
    if profile is not None and profile.class_id is not None:
        room = db.get(ClassRoom, profile.class_id)
        if room is not None:
            class_name = room.name
    return {
        "id": user.id,
        "username": user.username,
        "email": user.email,
        "role": user.role,
        "org_id": user.org_id,
        "is_active": user.is_active,
        "real_name": profile.real_name if profile else None,
        "phone": profile.phone if profile else None,
        "id_card": profile.id_card if profile else None,
        "student_no": profile.student_no if profile else user.username,
        "class_id": profile.class_id if profile else None,
        "class_name": class_name,
        "school_name": profile.school_name if profile else None,
        "major_name": profile.major_name if profile else None,
    }


def _class_staff_rows(db: Session, class_id: int) -> list[ClassStaffOut]:
    rows = db.scalars(select(ClassStaff).where(ClassStaff.class_id == class_id)).all()
    if not rows:
        return []
    user_ids = [r.user_id for r in rows]
    admins = {
        a.user_id: a
        for a in db.scalars(
            select(Admin).where(Admin.user_id.in_(user_ids), Admin.status == "APPROVED")
        ).all()
    }
    depts = {
        d.id: d
        for d in db.scalars(select(Department)).all()
    }
    out: list[ClassStaffOut] = []
    for row in rows:
        admin = admins.get(row.user_id)
        if admin is None:
            continue
        dept = depts.get(admin.department_id)
        out.append(
            ClassStaffOut(
                user_id=row.user_id,
                account=admin.account,
                real_name=admin.real_name,
                role=row.role,
                department_name=dept.name if dept else None,
            )
        )
    return out


def _class_out(db: Session, room: ClassRoom) -> ClassOut:
    count = len(db.scalars(select(ClassMember.user_id).where(ClassMember.class_id == room.id)).all())
    staff = _class_staff_rows(db, room.id)
    return ClassOut(
        id=room.id,
        org_id=room.org_id,
        name=room.name,
        created_by=room.created_by,
        created_at=room.created_at,
        member_count=count,
        academic_staff=[s for s in staff if s.role == "ACADEMIC"],
        instructor_staff=[s for s in staff if s.role == "INSTRUCTOR"],
    )


def _replace_class_staff(
    db: Session,
    *,
    room: ClassRoom,
    org_id: int,
    academic_user_ids: list[int] | None,
    instructor_user_ids: list[int] | None,
) -> None:
    if academic_user_ids is None and instructor_user_ids is None:
        return

    existing = db.scalars(select(ClassStaff).where(ClassStaff.class_id == room.id)).all()
    keep_by_user = {row.user_id: row for row in existing}
    desired: dict[int, str] = {}

    def _add(ids: list[int] | None, role: str) -> None:
        if ids is None:
            return
        for uid in ids:
            if uid in desired and desired[uid] != role:
                raise HTTPException(status_code=422, detail="同一老师不能同时担任教务与讲师")
            desired[uid] = role

    if academic_user_ids is None:
        for row in existing:
            if row.role == "ACADEMIC":
                desired[row.user_id] = "ACADEMIC"
    else:
        _add(academic_user_ids, "ACADEMIC")

    if instructor_user_ids is None:
        for row in existing:
            if row.role == "INSTRUCTOR":
                desired[row.user_id] = "INSTRUCTOR"
    else:
        _add(instructor_user_ids, "INSTRUCTOR")

    if desired:
        admins = db.scalars(
            select(Admin).where(
                Admin.user_id.in_(list(desired.keys())),
                Admin.status == "APPROVED",
            )
        ).all()
        admin_by_user = {a.user_id: a for a in admins}
        depts = {
            d.id: d
            for d in db.scalars(select(Department).where(Department.code.in_(("ACADEMIC", "INSTRUCTOR")))).all()
        }
        for uid, role in desired.items():
            admin = admin_by_user.get(uid)
            if admin is None:
                raise HTTPException(status_code=422, detail="教务/讲师必须是已通过审核的管理员")
            user = db.get(User, uid)
            if user is None or user.org_id != org_id or user.role != "admin":
                raise HTTPException(status_code=422, detail="教务/讲师必须是本组织管理员")
            dept = depts.get(admin.department_id)
            if dept is None or dept.code != role:
                label = "教务老师" if role == "ACADEMIC" else "讲师"
                raise HTTPException(
                    status_code=422,
                    detail=f"「{admin.real_name}」不属于{label}部门",
                )

    for uid, row in list(keep_by_user.items()):
        if uid not in desired:
            db.delete(row)
        elif row.role != desired[uid]:
            row.role = desired[uid]
    now = datetime.now(timezone.utc)
    for uid, role in desired.items():
        if uid not in keep_by_user:
            db.add(
                ClassStaff(
                    class_id=room.id,
                    user_id=uid,
                    role=role,
                    created_at=now,
                )
            )


@router.get("/classes/staff-options", response_model=list[ClassStaffOptionOut])
def list_class_staff_options(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Approved academic / instructor admins that can be assigned to a class."""
    depts = {
        d.id: d
        for d in db.scalars(
            select(Department).where(Department.code.in_(("ACADEMIC", "INSTRUCTOR")), Department.is_active.is_(True))
        ).all()
    }
    if not depts:
        return []
    rows = db.scalars(
        select(Admin).where(
            Admin.status == "APPROVED",
            Admin.department_id.in_(list(depts.keys())),
            Admin.hide_from_ui.is_(False),
        )
    ).all()
    out: list[ClassStaffOptionOut] = []
    for row in rows:
        user = db.get(User, row.user_id)
        if user is None or user.org_id != admin.org_id or not user.is_active:
            continue
        dept = depts[row.department_id]
        out.append(
            ClassStaffOptionOut(
                user_id=row.user_id,
                account=row.account,
                real_name=row.real_name,
                department_code=dept.code,
                department_name=dept.name,
            )
        )
    out.sort(key=lambda item: (item.department_code, item.real_name, item.account))
    return out


@router.get("/classes", response_model=list[ClassOut])
def list_classes(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    rows = db.scalars(select(ClassRoom).where(ClassRoom.org_id == admin.org_id).order_by(ClassRoom.id.desc())).all()
    return [_class_out(db, row) for row in rows]


@router.post("/classes", response_model=ClassOut, status_code=201)
def create_class(payload: ClassIn, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    room = ClassRoom(
        org_id=admin.org_id,
        name=payload.name.strip(),
        school_name=None,
        major_name=None,
        created_by=admin.id,
    )
    db.add(room)
    db.flush()
    try:
        _replace_class_staff(
            db,
            room=room,
            org_id=admin.org_id,
            academic_user_ids=payload.academic_user_ids,
            instructor_user_ids=payload.instructor_user_ids,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="同组织下班级名称已存在") from exc
    db.refresh(room)
    return _class_out(db, room)


@router.patch("/classes/{class_id}", response_model=ClassOut)
def update_class(
    class_id: int,
    payload: ClassUpdateIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    room = db.get(ClassRoom, class_id)
    if room is None or room.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="班级不存在")
    if payload.name is not None:
        room.name = payload.name.strip()
    try:
        _replace_class_staff(
            db,
            room=room,
            org_id=admin.org_id,
            academic_user_ids=payload.academic_user_ids,
            instructor_user_ids=payload.instructor_user_ids,
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="同组织下班级名称已存在") from exc
    db.refresh(room)
    return _class_out(db, room)


@router.delete("/classes/{class_id}", status_code=204)
def delete_class(class_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    """Delete an empty class. Member list is the source of truth for「有人」."""
    from .student_signup_models import StudentSignup

    room = db.get(ClassRoom, class_id)
    if room is None or room.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="班级不存在")

    member_count = db.scalar(select(ClassMember.user_id).where(ClassMember.class_id == class_id).limit(1))
    if member_count is not None:
        raise HTTPException(status_code=409, detail="班级仍有学生，请先移出全部学生后再删除")

    signup_count = db.scalar(select(StudentSignup.id).where(StudentSignup.class_id == class_id).limit(1))
    if signup_count is not None:
        raise HTTPException(status_code=409, detail="仍有学生注册记录关联该班级，无法删除")

    pending_change = db.scalar(
        select(ClassChangeRequest.id).where(
            ClassChangeRequest.status == "PENDING",
            or_(
                ClassChangeRequest.from_class_id == class_id,
                ClassChangeRequest.to_class_id == class_id,
            ),
        ).limit(1)
    )
    if pending_change is not None:
        raise HTTPException(status_code=409, detail="存在待审改班申请，请先处理后再删除该班级")

    # Stale profile anchors from older「移出」that only cleared class_members.
    now = datetime.now(timezone.utc)
    for profile in db.scalars(select(Student).where(Student.class_id == class_id)).all():
        profile.class_id = None
        profile.updated_at = now
        db.add(profile)

    # Historical transfer rows RESTRICT delete; drop them once the class is empty.
    for row in db.scalars(
        select(ClassChangeRequest).where(
            or_(
                ClassChangeRequest.from_class_id == class_id,
                ClassChangeRequest.to_class_id == class_id,
            )
        )
    ).all():
        db.delete(row)

    try:
        db.delete(room)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="班级仍被其他业务数据引用，无法删除") from exc


@router.get("/classes/{class_id}/members", response_model=list[StudentOut])
def list_class_members(class_id: int, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    room = db.get(ClassRoom, class_id)
    if room is None or room.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="班级不存在")
    user_ids = db.scalars(select(ClassMember.user_id).where(ClassMember.class_id == class_id)).all()
    if not user_ids:
        return []
    users = db.scalars(select(User).where(User.id.in_(user_ids)).order_by(User.id)).all()
    return [_student_out(db, user) for user in users]


@router.post("/classes/{class_id}/members", response_model=dict)
def add_class_members(
    class_id: int,
    payload: ClassMemberIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    room = db.get(ClassRoom, class_id)
    if room is None or room.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="班级不存在")
    students = db.scalars(
        select(User).where(
            User.id.in_(payload.user_ids),
            User.role == "student",
            User.org_id == admin.org_id,
        )
    ).all()
    if len(students) != len(set(payload.user_ids)):
        raise HTTPException(status_code=422, detail="存在无效或非本组织学生")
    added = 0
    now = datetime.now(timezone.utc)
    for student in students:
        exists = db.scalar(
            select(ClassMember.user_id).where(
                ClassMember.class_id == class_id,
                ClassMember.user_id == student.id,
            ).limit(1)
        )
        if exists is None:
            set_student_class_membership(db, user_id=student.id, class_id=class_id)
            added += 1
        profile = db.scalar(select(Student).where(Student.user_id == student.id))
        if profile is None:
            db.add(
                Student(
                    user_id=student.id,
                    student_no=student.username,
                    real_name=student.username,
                    phone=f"1{student.id:010d}",
                    class_id=class_id,
                    status="APPROVED",
                    reviewed_at=now,
                    created_at=now,
                    updated_at=now,
                )
            )
        elif profile.class_id != class_id:
            profile.class_id = class_id
            profile.updated_at = now
    db.commit()
    return {"added": added}


@router.delete("/classes/{class_id}/members/{user_id}", status_code=204)
def remove_class_member(
    class_id: int,
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    room = db.get(ClassRoom, class_id)
    if room is None or room.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="班级不存在")
    member = db.scalar(
        select(ClassMember).where(ClassMember.class_id == class_id, ClassMember.user_id == user_id)
    )
    if member is None:
        raise HTTPException(status_code=404, detail="成员不存在")
    db.delete(member)
    profile = db.scalar(select(Student).where(Student.user_id == user_id))
    if profile is not None and profile.class_id == class_id:
        profile.class_id = None
        profile.updated_at = datetime.now(timezone.utc)
        db.add(profile)
    db.commit()


@router.get("/students", response_model=StudentPageOut)
def list_students(
    keyword: str | None = Query(default=None, max_length=100),
    class_id: int | None = Query(default=None, gt=0),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=500),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """List approved students in the admin's organization (formal roster)."""
    approved_ids = db.scalars(
        select(Student.user_id).where(Student.status == "APPROVED")
    ).all()
    stmt = select(User).where(
        User.role == "student",
        User.org_id == admin.org_id,
        User.id.in_(approved_ids or [-1]),
    )
    if class_id is not None:
        room = db.get(ClassRoom, class_id)
        if room is None or room.org_id != admin.org_id:
            raise HTTPException(status_code=422, detail="班级不存在")
        class_user_ids = db.scalars(
            select(Student.user_id).where(
                Student.class_id == class_id,
                Student.status == "APPROVED",
            )
        ).all()
        stmt = stmt.where(User.id.in_(class_user_ids or [-1]))
    if keyword:
        like = f"%{keyword.strip()}%"
        # Bound LIKE via ORM; also match student profile name/no/phone.
        profile_ids = db.scalars(
            select(Student.user_id).where(
                Student.status == "APPROVED",
                (Student.student_no.ilike(like))
                | (Student.id_card.ilike(like))
                | (Student.real_name.ilike(like))
                | (Student.phone.ilike(like)),
            )
        ).all()
        stmt = stmt.where(
            (User.username.ilike(like)) | (User.email.ilike(like)) | (User.id.in_(profile_ids or [-1]))
        )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    users = db.scalars(
        stmt.order_by(User.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return StudentPageOut(
        items=[_student_out(db, user) for user in users],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.post("/students", response_model=StudentOut, status_code=201)
def create_student(
    payload: StudentCreateIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Any org admin may create a student account (login=phone, identity=id_card)."""
    classroom = _require_org_class(db, class_id=payload.class_id, org_id=admin.org_id)
    phone = payload.phone
    id_card = payload.id_card
    email = f"{phone}@students.example.com"
    if db.scalar(select(User).where(or_(User.username == phone, User.email == email))):
        raise HTTPException(status_code=409, detail="手机号已被注册为登录账号")
    if db.scalar(select(Student).where(or_(Student.phone == phone, Student.id_card == id_card))):
        raise HTTPException(status_code=409, detail="手机号或身份证号已被注册")

    now = datetime.now(timezone.utc)
    user = User(
        username=phone,
        email=email,
        password_hash=hash_password(payload.password),
        role="student",
        org_id=admin.org_id,
        is_active=payload.is_active,
    )
    db.add(user)
    db.flush()
    db.add(
        Student(
            user_id=user.id,
            student_no=None,
            real_name=payload.real_name,
            phone=phone,
            id_card=id_card,
            class_id=classroom.id,
            school_name=(payload.school_name or "").strip() or None,
            major_name=(payload.major_name or "").strip() or None,
            status="APPROVED",
            reviewed_by=admin.id,
            reviewed_at=now,
            created_at=now,
            updated_at=now,
        )
    )
    set_student_class_membership(db, user_id=user.id, class_id=classroom.id)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="手机号或身份证号已被注册") from exc
    db.refresh(user)
    return _student_out(db, user)


@router.patch("/students/{user_id}", response_model=StudentOut)
def update_student(
    user_id: int,
    payload: StudentUpdateIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Any org admin may update a student profile / class / password / active flag."""
    user = db.get(User, user_id)
    if user is None or user.role != "student" or user.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="学生不存在")
    profile = db.scalar(select(Student).where(Student.user_id == user_id))
    if profile is None:
        raise HTTPException(status_code=404, detail="学生资料不存在")

    now = datetime.now(timezone.utc)
    if payload.real_name is not None:
        profile.real_name = payload.real_name
    if payload.phone is not None:
        conflict = db.scalar(
            select(Student.id).where(Student.phone == payload.phone, Student.user_id != user_id).limit(1)
        )
        if conflict:
            raise HTTPException(status_code=409, detail="手机号已被使用")
        login_conflict = db.scalar(
            select(User.id).where(User.username == payload.phone, User.id != user_id).limit(1)
        )
        if login_conflict:
            raise HTTPException(status_code=409, detail="手机号已被其他账号用作登录名")
        profile.phone = payload.phone
        # Keep login account in sync with phone.
        user.username = payload.phone
        user.email = f"{payload.phone}@students.example.com"
    if "id_card" in payload.model_dump(exclude_unset=True):
        if payload.id_card is None:
            raise HTTPException(status_code=422, detail="身份证号不能清空")
        conflict = db.scalar(
            select(Student.id).where(
                Student.id_card == payload.id_card, Student.user_id != user_id
            ).limit(1)
        )
        if conflict:
            raise HTTPException(status_code=409, detail="身份证号已被使用")
        profile.id_card = payload.id_card
    if payload.class_id is not None and payload.class_id != profile.class_id:
        classroom = _require_org_class(db, class_id=payload.class_id, org_id=admin.org_id)
        profile.class_id = classroom.id
        set_student_class_membership(db, user_id=user.id, class_id=classroom.id)
        # Admin-driven class change supersedes pending student requests.
        for row in db.scalars(
            select(ClassChangeRequest).where(
                ClassChangeRequest.user_id == user_id,
                ClassChangeRequest.status == "PENDING",
            )
        ).all():
            row.status = "REJECTED"
            row.reviewed_by = admin.id
            row.reviewed_at = now
            row.reject_reason = "管理员已直接调整班级"
    fields_set = payload.model_fields_set
    if "school_name" in fields_set:
        profile.school_name = (payload.school_name or "").strip() or None
    if "major_name" in fields_set:
        profile.major_name = (payload.major_name or "").strip() or None
    if payload.password is not None:
        user.password_hash = hash_password(payload.password)
    if payload.is_active is not None:
        user.is_active = payload.is_active
    profile.updated_at = now
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="学生资料冲突，无法更新") from exc
    db.refresh(user)
    return _student_out(db, user)


@router.delete("/students/{user_id}", status_code=204)
def delete_student(
    user_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Any org admin may permanently delete a student account in their org."""
    user = db.get(User, user_id)
    if user is None or user.role != "student" or user.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="学生不存在")

    # Clear dependent rows explicitly (SQLite may not enforce ON DELETE CASCADE).
    for session in db.scalars(select(PracticeSession).where(PracticeSession.user_id == user_id)).all():
        db.delete(session)
    for attempt in db.scalars(select(ExamAttempt).where(ExamAttempt.user_id == user_id)).all():
        db.delete(attempt)
    for row in db.scalars(select(ClassChangeRequest).where(ClassChangeRequest.user_id == user_id)).all():
        db.delete(row)
    for row in db.scalars(select(ClassMember).where(ClassMember.user_id == user_id)).all():
        db.delete(row)
    profile = db.scalar(select(Student).where(Student.user_id == user_id))
    if profile is not None:
        db.delete(profile)
    db.flush()

    db.delete(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="该学生仍有关联业务数据，无法删除") from exc

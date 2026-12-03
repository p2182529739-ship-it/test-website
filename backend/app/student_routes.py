"""Student profile and class-change requests. ORM queries only."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload
import re

from .class_membership import set_student_class_membership
from .db import get_db
from .models import User
from .org_models import ClassChangeRequest, ClassRoom, Student
from .security import current_user, require_admin

router = APIRouter(tags=["students"])


class PublicClassOut(BaseModel):
    id: int
    name: str
    model_config = ConfigDict(from_attributes=True)


class StudentProfileOut(BaseModel):
    user_id: int
    student_no: str | None = None
    id_card: str | None = None
    real_name: str
    phone: str
    class_id: int | None = None
    class_name: str | None = None
    pending_class_change: dict | None = None


class StudentProfileUpdate(BaseModel):
    real_name: str | None = Field(default=None, min_length=2, max_length=50)
    phone: str | None = Field(default=None, min_length=11, max_length=20)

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


class ClassChangeCreate(BaseModel):
    to_class_id: int = Field(gt=0)


class ClassChangeReject(BaseModel):
    reason: str | None = Field(default=None, max_length=255)


class ClassChangeOut(BaseModel):
    id: int
    user_id: int
    student_no: str | None = None
    real_name: str | None = None
    from_class_id: int | None = None
    from_class_name: str | None = None
    to_class_id: int
    to_class_name: str
    status: str
    reject_reason: str | None = None
    created_at: datetime
    reviewed_at: datetime | None = None


def _require_student(user: User) -> User:
    if user.role != "student":
        raise HTTPException(status_code=403, detail="仅学生可访问")
    return user


def _load_student(db: Session, user_id: int) -> Student:
    student = db.scalar(
        select(Student).options(joinedload(Student.classroom)).where(Student.user_id == user_id)
    )
    if student is None:
        raise HTTPException(status_code=404, detail="学生资料不存在，请联系管理员补全档案")
    return student


def _pending_change(db: Session, user_id: int) -> ClassChangeRequest | None:
    return db.scalar(
        select(ClassChangeRequest)
        .where(ClassChangeRequest.user_id == user_id, ClassChangeRequest.status == "PENDING")
        .order_by(ClassChangeRequest.id.desc())
        .limit(1)
    )


def _change_out(db: Session, row: ClassChangeRequest, student: Student | None = None) -> dict:
    from_class = db.get(ClassRoom, row.from_class_id) if row.from_class_id is not None else None
    to_class = db.get(ClassRoom, row.to_class_id)
    if student is None:
        student = db.scalar(select(Student).where(Student.user_id == row.user_id))
    return {
        "id": row.id,
        "user_id": row.user_id,
        "student_no": student.student_no if student else None,
        "real_name": student.real_name if student else None,
        "from_class_id": row.from_class_id,
        "from_class_name": from_class.name if from_class else "待选择",
        "to_class_id": row.to_class_id,
        "to_class_name": to_class.name if to_class else "",
        "status": row.status,
        "reject_reason": row.reject_reason,
        "created_at": row.created_at,
        "reviewed_at": row.reviewed_at,
    }


@router.get("/public/classes", response_model=list[PublicClassOut])
def list_public_classes(db: Session = Depends(get_db)):
    """Classes available for student registration / class-change selection."""
    return list(
        db.scalars(select(ClassRoom).where(ClassRoom.org_id == 1).order_by(ClassRoom.name.asc(), ClassRoom.id.asc())).all()
    )


@router.get("/student/profile", response_model=StudentProfileOut)
def get_student_profile(db: Session = Depends(get_db), user: User = Depends(current_user)):
    _require_student(user)
    student = _load_student(db, user.id)
    pending = _pending_change(db, user.id)
    return {
        "user_id": student.user_id,
        "student_no": student.student_no,
        "id_card": student.id_card,
        "real_name": student.real_name,
        "phone": student.phone,
        "class_id": student.class_id,
        "class_name": student.classroom.name if student.classroom else None,
        "pending_class_change": _change_out(db, pending, student) if pending else None,
    }


@router.patch("/student/profile", response_model=StudentProfileOut)
def update_student_profile(
    payload: StudentProfileUpdate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    _require_student(user)
    student = _load_student(db, user.id)
    if payload.real_name is not None:
        student.real_name = payload.real_name
    if payload.phone is not None:
        conflict = db.scalar(
            select(Student.id).where(Student.phone == payload.phone, Student.user_id != user.id).limit(1)
        )
        if conflict:
            raise HTTPException(status_code=409, detail="手机号已被使用")
        login_conflict = db.scalar(
            select(User.id).where(User.username == payload.phone, User.id != user.id).limit(1)
        )
        if login_conflict:
            raise HTTPException(status_code=409, detail="手机号已被其他账号用作登录名")
        account = db.get(User, user.id)
        if account is None:
            raise HTTPException(status_code=404, detail="账号不存在")
        student.phone = payload.phone
        account.username = payload.phone
        account.email = f"{payload.phone}@students.example.com"
    student.updated_at = datetime.now(timezone.utc)
    db.commit()
    return get_student_profile(db=db, user=user)


@router.post("/student/class-change-requests", response_model=ClassChangeOut, status_code=201)
def request_class_change(
    payload: ClassChangeCreate,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    _require_student(user)
    student = _load_student(db, user.id)
    if _pending_change(db, user.id):
        raise HTTPException(status_code=409, detail="已有待审核的改班申请")
    target = db.get(ClassRoom, payload.to_class_id)
    if target is None or target.org_id != user.org_id:
        raise HTTPException(status_code=422, detail="目标班级不存在")
    if target.id == student.class_id:
        raise HTTPException(status_code=422, detail="目标班级与当前班级相同")
    row = ClassChangeRequest(
        user_id=user.id,
        from_class_id=student.class_id,
        to_class_id=target.id,
        status="PENDING",
        created_at=datetime.now(timezone.utc),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _change_out(db, row, student)


@router.get("/admin/class-change-requests", response_model=list[ClassChangeOut])
def list_class_change_requests(
    status: str | None = Query(default="PENDING"),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    query = select(ClassChangeRequest).order_by(ClassChangeRequest.created_at.desc(), ClassChangeRequest.id.desc())
    if status:
        if status not in {"PENDING", "APPROVED", "REJECTED"}:
            raise HTTPException(status_code=422, detail="无效状态")
        query = query.where(ClassChangeRequest.status == status)
    rows = list(db.scalars(query).all())
    # Scope to admin org via student/user.
    result = []
    for row in rows:
        user = db.get(User, row.user_id)
        if user is None or user.org_id != admin.org_id:
            continue
        result.append(_change_out(db, row))
    return result


@router.post("/admin/class-change-requests/{request_id}/approve", response_model=ClassChangeOut)
def approve_class_change(
    request_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    row = db.get(ClassChangeRequest, request_id)
    if row is None:
        raise HTTPException(status_code=404, detail="申请不存在")
    user = db.get(User, row.user_id)
    if user is None or user.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="申请不存在")
    if row.status != "PENDING":
        raise HTTPException(status_code=409, detail="该申请已处理")
    student = _load_student(db, row.user_id)
    target = db.get(ClassRoom, row.to_class_id)
    if target is None or target.org_id != admin.org_id:
        raise HTTPException(status_code=422, detail="目标班级不存在")

    student.class_id = target.id
    student.updated_at = datetime.now(timezone.utc)
    set_student_class_membership(db, user_id=student.user_id, class_id=target.id)
    row.status = "APPROVED"
    row.reviewed_by = admin.id
    row.reviewed_at = datetime.now(timezone.utc)
    row.reject_reason = None
    db.commit()
    db.refresh(row)
    return _change_out(db, row, student)


@router.post("/admin/class-change-requests/{request_id}/reject", response_model=ClassChangeOut)
def reject_class_change(
    request_id: int,
    body: ClassChangeReject = ClassChangeReject(),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    row = db.get(ClassChangeRequest, request_id)
    if row is None:
        raise HTTPException(status_code=404, detail="申请不存在")
    user = db.get(User, row.user_id)
    if user is None or user.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="申请不存在")
    if row.status != "PENDING":
        raise HTTPException(status_code=409, detail="该申请已处理")
    row.status = "REJECTED"
    row.reviewed_by = admin.id
    row.reviewed_at = datetime.now(timezone.utc)
    row.reject_reason = body.reason.strip() if body.reason else None
    db.commit()
    db.refresh(row)
    return _change_out(db, row)

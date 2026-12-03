"""Helpers for admin department privileges. All lookups use bound ORM parameters."""

from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from .models import Admin, Department, User


def admin_to_out(admin: Admin) -> dict:
    dept = admin.department
    user = admin.user
    return {
        "id": admin.id,
        "account": admin.account,
        "real_name": admin.real_name,
        "phone": admin.phone,
        "id_card": admin.id_card,
        "department_id": admin.department_id,
        "department_name": dept.name if dept else "",
        "department_is_supervisory": bool(dept.is_supervisory) if dept else False,
        "user_id": admin.user_id,
        "status": admin.status,
        "is_active": bool(user.is_active) if user is not None else False,
        "reject_reason": admin.reject_reason,
        "reviewed_at": admin.reviewed_at,
        "created_at": admin.created_at,
    }


def load_admin_profile(db: Session, user_id: int) -> Admin | None:
    return db.scalar(
        select(Admin)
        .options(joinedload(Admin.department), joinedload(Admin.user))
        .where(Admin.user_id == user_id)
    )


def admin_hidden_from_ui(admin: Admin | None) -> bool:
    """True when this admin must not appear in frontend directories."""
    return bool(admin is not None and getattr(admin, "hide_from_ui", False))


def user_hidden_from_ui(db: Session, user: User) -> bool:
    if user.role != "admin":
        return False
    return admin_hidden_from_ui(load_admin_profile(db, user.id))


def require_approved_admin(db: Session, reviewer: User) -> Admin:
    profile = load_admin_profile(db, reviewer.id)
    if profile is None or profile.status != "APPROVED" or not reviewer.is_active:
        raise HTTPException(status_code=403, detail="仅已通过审核的管理员可执行该操作")
    return profile


def require_supervisory_admin(db: Session, reviewer: User) -> Admin:
    profile = require_approved_admin(db, reviewer)
    if profile.department is None or not profile.department.is_supervisory:
        raise HTTPException(status_code=403, detail="仅主管部门管理员可执行该操作")
    return profile


def get_active_department(db: Session, department_id: int) -> Department:
    dept = db.get(Department, department_id)
    if dept is None or not dept.is_active:
        raise HTTPException(status_code=422, detail="部门不存在或已停用")
    return dept


def has_approved_supervisory_admin(db: Session, org_id: int) -> bool:
    return (
        db.scalar(
            select(Admin.id)
            .join(User, User.id == Admin.user_id)
            .join(Department, Department.id == Admin.department_id)
            .where(
                Admin.status == "APPROVED",
                User.org_id == org_id,
                User.is_active.is_(True),
                Department.is_supervisory.is_(True),
            )
            .limit(1)
        )
        is not None
    )

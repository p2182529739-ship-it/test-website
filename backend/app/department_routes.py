"""Department listing and supervisory CRUD. ORM-only queries (no string-built SQL)."""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .admin_access import require_supervisory_admin
from .db import get_db
from .models import Admin, Department, User
from .schemas import DepartmentCreate, DepartmentOut, DepartmentUpdate
from .security import require_admin

router = APIRouter(tags=["departments"])


@router.get("/departments", response_model=list[DepartmentOut])
def list_public_departments(db: Session = Depends(get_db)):
    """Active departments for admin registration dropdown (public)."""
    return list(
        db.scalars(
            select(Department)
            .where(Department.is_active.is_(True))
            .order_by(Department.sort_order.asc(), Department.id.asc())
        ).all()
    )


@router.get("/admin/departments", response_model=list[DepartmentOut])
def list_admin_departments(
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
):
    require_supervisory_admin(db, actor)
    return list(
        db.scalars(select(Department).order_by(Department.sort_order.asc(), Department.id.asc())).all()
    )


@router.post("/admin/departments", response_model=DepartmentOut, status_code=201)
def create_department(
    data: DepartmentCreate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
):
    require_supervisory_admin(db, actor)
    dept = Department(
        code=data.code.strip().upper(),
        name=data.name,
        is_supervisory=False,
        is_system=False,
        is_active=data.is_active,
        sort_order=data.sort_order,
        created_at=datetime.now(timezone.utc),
    )
    db.add(dept)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="部门编码或名称已存在")
    db.refresh(dept)
    return dept


@router.patch("/admin/departments/{department_id}", response_model=DepartmentOut)
def update_department(
    department_id: int,
    data: DepartmentUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
):
    require_supervisory_admin(db, actor)
    dept = db.get(Department, department_id)
    if dept is None:
        raise HTTPException(status_code=404, detail="部门不存在")
    if data.name is not None:
        dept.name = data.name
    if data.sort_order is not None:
        dept.sort_order = data.sort_order
    if data.is_active is not None:
        if dept.is_supervisory and data.is_active is False:
            raise HTTPException(status_code=400, detail="不能停用主管部门")
        dept.is_active = data.is_active
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="部门名称已存在")
    db.refresh(dept)
    return dept


@router.delete("/admin/departments/{department_id}", status_code=204)
def delete_department(
    department_id: int,
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
):
    require_supervisory_admin(db, actor)
    dept = db.get(Department, department_id)
    if dept is None:
        raise HTTPException(status_code=404, detail="部门不存在")
    if dept.is_supervisory or dept.is_system:
        raise HTTPException(status_code=400, detail="系统预置或主管部门不可删除")
    in_use = db.scalar(select(func.count()).select_from(Admin).where(Admin.department_id == department_id)) or 0
    if in_use > 0:
        raise HTTPException(status_code=409, detail="仍有管理员归属该部门，无法删除")
    db.delete(dept)
    db.commit()
    return None

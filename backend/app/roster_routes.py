"""Local student roster import and student registration review."""

from __future__ import annotations

import csv
import io
import re
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from openpyxl import Workbook, load_workbook
from openpyxl.utils.exceptions import InvalidFileException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from .db import get_db
from .models import User
from .org_models import ClassRoom, Student
from .roster_models import RosterImportBatch, RosterStudent
from .security import require_admin
from .student_signup_models import StudentSignup
from .student_signup_service import join_signup_to_roster

router = APIRouter(tags=["roster"])

STUDENT_STATUSES = {"PENDING", "APPROVED", "REJECTED"}

HEADER_ALIASES: dict[str, tuple[str, ...]] = {
    "student_no": ("学号", "student_no", "studentno", "学生学号"),
    "real_name": ("姓名", "real_name", "name", "学生姓名"),
    "id_card": ("身份证", "身份证号", "id_card", "idcard"),
    "phone": ("手机", "手机号", "电话", "phone"),
    "school_name": ("学校", "院校", "school", "school_name"),
    "major_name": ("专业", "major", "major_name"),
    "class_name": ("班级", "班级名称", "class", "class_name"),
    "external_ref": ("外部编号", "external_ref", "ref"),
}


class RosterStudentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    student_no: str | None = None
    real_name: str
    id_card: str
    phone: str | None = None
    school_name: str | None = None
    major_name: str | None = None
    class_name: str
    external_ref: str | None = None
    claimed_user_id: int | None = None
    synced_at: datetime


class RosterStudentCreate(BaseModel):
    real_name: str = Field(min_length=2, max_length=50)
    id_card: str = Field(min_length=15, max_length=32)
    phone: str | None = Field(default=None, max_length=20)
    school_name: str | None = Field(default=None, max_length=120)
    major_name: str | None = Field(default=None, max_length=120)
    class_name: str = Field(min_length=1, max_length=255)
    student_no: str | None = Field(default=None, max_length=50)
    external_ref: str | None = Field(default=None, max_length=100)


class RosterStudentUpdate(BaseModel):
    real_name: str | None = Field(default=None, min_length=2, max_length=50)
    id_card: str | None = Field(default=None, min_length=15, max_length=32)
    phone: str | None = Field(default=None, max_length=20)
    school_name: str | None = Field(default=None, max_length=120)
    major_name: str | None = Field(default=None, max_length=120)
    class_name: str | None = Field(default=None, min_length=1, max_length=255)
    student_no: str | None = Field(default=None, max_length=50)
    external_ref: str | None = Field(default=None, max_length=100)


class RosterPageOut(BaseModel):
    items: list[RosterStudentOut]
    total: int
    page: int
    page_size: int


class RosterBatchOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    total_rows: int
    success_rows: int
    failed_rows: int
    error_summary: str | None = None
    created_by: int
    created_at: datetime


class RosterImportResult(BaseModel):
    batch_id: int
    total_rows: int
    success_rows: int
    failed_rows: int
    classes_created: int
    error_summary: str | None = None


class StudentRegistrationOut(BaseModel):
    id: int
    user_id: int | None = None
    student_no: str | None = None
    real_name: str
    phone: str
    id_card: str | None = None
    class_id: int
    class_name: str | None = None
    status: str
    reject_reason: str | None = None
    auto_approved: bool = False
    roster_joined: bool = False
    created_at: datetime
    roster_real_name: str | None = None
    roster_id_card: str | None = None
    roster_phone: str | None = None
    roster_class_name: str | None = None
    roster_school_name: str | None = None
    roster_major_name: str | None = None
    name_mismatch: bool = False
    id_card_mismatch: bool = False
    class_mismatch: bool = False


class StudentRejectIn(BaseModel):
    reason: str | None = Field(default=None, max_length=255)


def _normalize_header(value: object) -> str:
    text = str(value or "").strip().lower().replace(" ", "").replace("_", "")
    return text


def _map_headers(raw_headers: list[object]) -> dict[str, int]:
    normalized = [_normalize_header(h) for h in raw_headers]
    mapping: dict[str, int] = {}
    for field, aliases in HEADER_ALIASES.items():
        alias_norms = {_normalize_header(a) for a in aliases}
        for idx, header in enumerate(normalized):
            if header in alias_norms:
                mapping[field] = idx
                break
    return mapping


def _cell(row: list[object], mapping: dict[str, int], field: str) -> str:
    idx = mapping.get(field)
    if idx is None or idx >= len(row):
        return ""
    value = row[idx]
    if value is None:
        return ""
    return str(value).strip()


def _normalize_id_card(value: str) -> str | None:
    card = value.strip().upper()
    if not card:
        return None
    if not re.fullmatch(r"\d{15}|\d{17}[\dX]", card):
        raise ValueError("身份证号格式不正确")
    return card


def _normalize_phone(value: str) -> str | None:
    phone = value.strip()
    if not phone:
        return None
    if not re.fullmatch(r"1\d{10}", phone):
        raise ValueError("手机号须为 11 位中国大陆号码")
    return phone


def _read_rows(file: UploadFile, raw: bytes) -> list[list[object]]:
    name = (file.filename or "").lower()
    if name.endswith(".csv"):
        # Prefer utf-8-sig for Excel-exported CSV; fall back to gbk.
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("gbk")
        reader = csv.reader(io.StringIO(text))
        return [list(row) for row in reader if any(str(c).strip() for c in row)]

    if name.endswith(".xlsx") or name.endswith(".xlsm"):
        try:
            wb = load_workbook(io.BytesIO(raw), read_only=True, data_only=True)
        except InvalidFileException as exc:
            raise HTTPException(status_code=422, detail="无法解析 Excel 文件") from exc
        ws = wb.active
        rows: list[list[object]] = []
        for row in ws.iter_rows(values_only=True):
            values = list(row)
            if any(v is not None and str(v).strip() for v in values):
                rows.append(values)
        wb.close()
        return rows

    raise HTTPException(status_code=422, detail="仅支持 .xlsx / .csv 花名册文件")


def _ensure_class(
    db: Session,
    *,
    org_id: int,
    admin_id: int,
    class_name: str,
    school_name: str | None,
    major_name: str | None,
    cache: dict[str, ClassRoom],
) -> tuple[ClassRoom, bool]:
    # school/major belong to students/roster rows, not classes.
    _ = school_name, major_name
    key = class_name
    if key in cache:
        return cache[key], False

    room = db.scalar(
        select(ClassRoom).where(ClassRoom.org_id == org_id, ClassRoom.name == class_name)
    )
    created = False
    if room is None:
        room = ClassRoom(
            org_id=org_id,
            name=class_name,
            school_name=None,
            major_name=None,
            created_by=admin_id,
        )
        db.add(room)
        db.flush()
        created = True
    cache[key] = room
    return room, created


def _registration_out(db: Session, signup: StudentSignup) -> StudentRegistrationOut:
    room = db.get(ClassRoom, signup.class_id)
    student = None
    if signup.user_id is not None:
        student = db.scalar(select(Student).where(Student.user_id == signup.user_id))
    roster = db.scalar(
        select(RosterStudent).where(
            RosterStudent.org_id == signup.org_id,
            RosterStudent.id_card == signup.id_card,
        )
    )
    roster_class = roster.class_name if roster else None
    return StudentRegistrationOut(
        id=signup.id,
        user_id=signup.user_id,
        student_no=student.student_no if student else None,
        real_name=signup.real_name,
        phone=signup.phone,
        id_card=signup.id_card,
        class_id=signup.class_id,
        class_name=room.name if room else None,
        status=signup.status,
        reject_reason=signup.reject_reason,
        auto_approved=bool(signup.auto_approved),
        roster_joined=bool(signup.roster_joined),
        created_at=signup.created_at,
        roster_real_name=roster.real_name if roster else None,
        roster_id_card=roster.id_card if roster else None,
        roster_phone=roster.phone if roster else None,
        roster_class_name=roster_class,
        roster_school_name=roster.school_name if roster else None,
        roster_major_name=roster.major_name if roster else None,
        name_mismatch=bool(roster and roster.real_name != signup.real_name),
        id_card_mismatch=bool(
            roster and roster.id_card and roster.id_card != signup.id_card
        ),
        class_mismatch=bool(roster and room and roster.class_name != room.name),
    )


def _parse_optional_phone(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    return _normalize_phone(text)


def _parse_optional_student_no(value: str | None) -> str | None:
    if value is None:
        return None
    text = value.strip()
    if not text:
        return None
    if not re.fullmatch(r"[a-zA-Z0-9_]{3,50}", text):
        raise HTTPException(status_code=422, detail="学号格式无效（3-50 位字母数字下划线）")
    return text


def _get_org_roster(db: Session, roster_id: int, admin: User) -> RosterStudent:
    row = db.get(RosterStudent, roster_id)
    if row is None or row.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="花名册记录不存在")
    return row


@router.get("/admin/roster", response_model=RosterPageOut)
def list_roster(
    keyword: str | None = Query(default=None, max_length=100),
    class_name: str | None = Query(default=None, max_length=255),
    claimed: bool | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    stmt = select(RosterStudent).where(RosterStudent.org_id == admin.org_id)
    if keyword:
        like = f"%{keyword.strip()}%"
        stmt = stmt.where(
            or_(
                RosterStudent.student_no.ilike(like),
                RosterStudent.real_name.ilike(like),
                RosterStudent.class_name.ilike(like),
                RosterStudent.id_card.ilike(like),
                RosterStudent.phone.ilike(like),
            )
        )
    if class_name:
        stmt = stmt.where(RosterStudent.class_name == class_name.strip())
    if claimed is True:
        stmt = stmt.where(RosterStudent.claimed_user_id.is_not(None))
    elif claimed is False:
        stmt = stmt.where(RosterStudent.claimed_user_id.is_(None))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(RosterStudent.class_name.asc(), RosterStudent.id_card.asc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return RosterPageOut(
        items=[RosterStudentOut.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/admin/roster/class-names", response_model=list[str])
def list_roster_class_names(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    rows = db.scalars(
        select(RosterStudent.class_name)
        .where(RosterStudent.org_id == admin.org_id)
        .distinct()
        .order_by(RosterStudent.class_name.asc())
    ).all()
    return [name for name in rows if name]


@router.post("/admin/roster", response_model=RosterStudentOut, status_code=201)
def create_roster_student(
    payload: RosterStudentCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    try:
        id_card = _normalize_id_card(payload.id_card)
        phone = _parse_optional_phone(payload.phone)
        student_no = _parse_optional_student_no(payload.student_no)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if not id_card:
        raise HTTPException(status_code=422, detail="身份证号不能为空")

    exists = db.scalar(
        select(RosterStudent).where(
            RosterStudent.org_id == admin.org_id,
            RosterStudent.id_card == id_card,
        )
    )
    if exists is not None:
        raise HTTPException(status_code=409, detail="该身份证已在花名册中")

    class_name = payload.class_name.strip()
    _ensure_class(
        db,
        org_id=admin.org_id,
        admin_id=admin.id,
        class_name=class_name,
        school_name=payload.school_name,
        major_name=payload.major_name,
        cache={},
    )
    now = datetime.now(timezone.utc)
    row = RosterStudent(
        org_id=admin.org_id,
        student_no=student_no,
        real_name=payload.real_name.strip(),
        id_card=id_card,
        phone=phone,
        school_name=(payload.school_name or "").strip() or None,
        major_name=(payload.major_name or "").strip() or None,
        class_name=class_name,
        external_ref=(payload.external_ref or "").strip() or None,
        synced_at=now,
        created_at=now,
        updated_at=now,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return RosterStudentOut.model_validate(row)


@router.get("/admin/roster/batches", response_model=list[RosterBatchOut])
def list_roster_batches(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    rows = db.scalars(
        select(RosterImportBatch)
        .where(RosterImportBatch.org_id == admin.org_id)
        .order_by(RosterImportBatch.id.desc())
        .limit(50)
    ).all()
    return [RosterBatchOut.model_validate(r) for r in rows]


@router.get("/admin/roster/template")
def download_roster_template(admin: User = Depends(require_admin)):
    from fastapi.responses import StreamingResponse

    _ = admin
    wb = Workbook()
    ws = wb.active
    ws.title = "花名册"
    ws.append(["姓名", "身份证", "手机", "学校", "专业", "班级", "学号"])
    ws.append(
        [
            "张三",
            "110101200001011234",
            "13800138000",
            "示例学院",
            "计算机",
            "一班",
            "20260001",
        ]
    )
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": 'attachment; filename="roster-template.xlsx"'
        },
    )


@router.post("/admin/roster/import", response_model=RosterImportResult)
async def import_roster(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    raw = await file.read()
    if not raw:
        raise HTTPException(status_code=422, detail="文件为空")
    rows = _read_rows(file, raw)
    if not rows:
        raise HTTPException(status_code=422, detail="文件无有效数据行")

    mapping = _map_headers(list(rows[0]))
    if "id_card" not in mapping or "real_name" not in mapping or "class_name" not in mapping:
        raise HTTPException(
            status_code=422,
            detail="表头须至少包含：身份证、姓名、班级",
        )

    now = datetime.now(timezone.utc)
    batch = RosterImportBatch(
        org_id=admin.org_id,
        filename=(file.filename or "roster.xlsx")[:255],
        total_rows=0,
        success_rows=0,
        failed_rows=0,
        created_by=admin.id,
        created_at=now,
    )
    db.add(batch)
    db.flush()

    class_cache: dict[str, ClassRoom] = {}
    classes_created = 0
    success = 0
    failed = 0
    errors: list[str] = []

    for line_no, row in enumerate(rows[1:], start=2):
        real_name = _cell(row, mapping, "real_name")
        class_name = _cell(row, mapping, "class_name")
        raw_id_card = _cell(row, mapping, "id_card")
        if not raw_id_card and not real_name and not class_name:
            continue
        batch.total_rows += 1
        try:
            id_card = _normalize_id_card(raw_id_card)
            if not id_card:
                raise ValueError("身份证号不能为空")
            if len(real_name) < 2:
                raise ValueError("姓名无效")
            if not class_name:
                raise ValueError("班级不能为空")
            phone = _normalize_phone(_cell(row, mapping, "phone"))
            school_name = _cell(row, mapping, "school_name") or None
            major_name = _cell(row, mapping, "major_name") or None
            external_ref = _cell(row, mapping, "external_ref") or None
            # Optional legacy column; ignored for matching.
            student_no = _cell(row, mapping, "student_no") or None
            if student_no and not re.fullmatch(r"[a-zA-Z0-9_]{3,50}", student_no):
                student_no = None

            _, created = _ensure_class(
                db,
                org_id=admin.org_id,
                admin_id=admin.id,
                class_name=class_name,
                school_name=school_name,
                major_name=major_name,
                cache=class_cache,
            )
            if created:
                classes_created += 1

            existing = db.scalar(
                select(RosterStudent).where(
                    RosterStudent.org_id == admin.org_id,
                    RosterStudent.id_card == id_card,
                )
            )
            if existing is None:
                db.add(
                    RosterStudent(
                        org_id=admin.org_id,
                        student_no=student_no,
                        real_name=real_name,
                        id_card=id_card,
                        phone=phone,
                        school_name=school_name,
                        major_name=major_name,
                        class_name=class_name,
                        external_ref=external_ref,
                        batch_id=batch.id,
                        synced_at=now,
                        created_at=now,
                        updated_at=now,
                    )
                )
            else:
                existing.real_name = real_name
                existing.student_no = student_no
                existing.phone = phone
                existing.school_name = school_name
                existing.major_name = major_name
                existing.class_name = class_name
                if external_ref:
                    existing.external_ref = external_ref
                existing.batch_id = batch.id
                existing.synced_at = now
                existing.updated_at = now
            success += 1
        except Exception as exc:  # noqa: BLE001 — collect per-row errors for import summary
            failed += 1
            if len(errors) < 20:
                errors.append(f"第{line_no}行：{exc}")

    batch.success_rows = success
    batch.failed_rows = failed
    batch.error_summary = "\n".join(errors) if errors else None
    db.commit()
    return RosterImportResult(
        batch_id=batch.id,
        total_rows=batch.total_rows,
        success_rows=success,
        failed_rows=failed,
        classes_created=classes_created,
        error_summary=batch.error_summary,
    )


@router.patch("/admin/roster/{roster_id}", response_model=RosterStudentOut)
def update_roster_student(
    roster_id: int,
    payload: RosterStudentUpdate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    row = _get_org_roster(db, roster_id, admin)
    data = payload.model_dump(exclude_unset=True)
    if not data:
        return RosterStudentOut.model_validate(row)

    try:
        if "id_card" in data and data["id_card"] is not None:
            id_card = _normalize_id_card(data["id_card"])
            if not id_card:
                raise ValueError("身份证号不能为空")
            conflict = db.scalar(
                select(RosterStudent).where(
                    RosterStudent.org_id == admin.org_id,
                    RosterStudent.id_card == id_card,
                    RosterStudent.id != row.id,
                )
            )
            if conflict is not None:
                raise HTTPException(status_code=409, detail="该身份证已在花名册中")
            row.id_card = id_card
        if "phone" in data:
            row.phone = _parse_optional_phone(data["phone"])
        if "student_no" in data:
            row.student_no = _parse_optional_student_no(data["student_no"])
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    if "real_name" in data and data["real_name"] is not None:
        row.real_name = data["real_name"].strip()
    if "school_name" in data:
        row.school_name = (data["school_name"] or "").strip() or None
    if "major_name" in data:
        row.major_name = (data["major_name"] or "").strip() or None
    if "class_name" in data and data["class_name"] is not None:
        class_name = data["class_name"].strip()
        if not class_name:
            raise HTTPException(status_code=422, detail="班级不能为空")
        _ensure_class(
            db,
            org_id=admin.org_id,
            admin_id=admin.id,
            class_name=class_name,
            school_name=row.school_name,
            major_name=row.major_name,
            cache={},
        )
        row.class_name = class_name
    if "external_ref" in data:
        row.external_ref = (data["external_ref"] or "").strip() or None

    row.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(row)
    return RosterStudentOut.model_validate(row)


@router.delete("/admin/roster/{roster_id}")
def delete_roster_student(
    roster_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    row = _get_org_roster(db, roster_id, admin)
    if row.claimed_user_id is not None:
        raise HTTPException(
            status_code=409,
            detail="已认领的花名册记录不能删除（学生已注册绑定）",
        )
    db.delete(row)
    db.commit()
    return {"ok": True}


@router.get("/admin/student-registrations", response_model=list[StudentRegistrationOut])
def list_student_registrations(
    status: str | None = Query(default="PENDING"),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """PENDING = awaiting roster join; APPROVED = joined; REJECTED = rejected."""
    stmt = (
        select(StudentSignup)
        .where(StudentSignup.org_id == admin.org_id)
        .order_by(StudentSignup.created_at.desc(), StudentSignup.id.desc())
    )
    if status:
        if status not in STUDENT_STATUSES:
            raise HTTPException(status_code=422, detail="无效的审核状态")
        if status == "PENDING":
            stmt = stmt.where(
                StudentSignup.roster_joined.is_(False),
                StudentSignup.status != "REJECTED",
            )
        elif status == "APPROVED":
            stmt = stmt.where(
                StudentSignup.roster_joined.is_(True),
                StudentSignup.status == "APPROVED",
            )
        else:
            stmt = stmt.where(StudentSignup.status == "REJECTED")
    rows = db.scalars(stmt.limit(200)).all()
    return [_registration_out(db, row) for row in rows]


@router.post(
    "/admin/student-registrations/{registration_id}/approve",
    response_model=StudentRegistrationOut,
)
def approve_student_registration(
    registration_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Teacher review: ensure account exists, then join into roster_students."""
    signup = db.get(StudentSignup, registration_id)
    if signup is None or signup.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="注册申请不存在")
    if signup.status == "REJECTED":
        raise HTTPException(status_code=409, detail="该申请已驳回，不能加入花名册")
    if signup.roster_joined:
        raise HTTPException(status_code=409, detail="该申请已加入花名册，不能重复操作")

    join_signup_to_roster(db, signup, reviewer=admin)
    db.commit()
    db.refresh(signup)
    return _registration_out(db, signup)


@router.post(
    "/admin/student-registrations/{registration_id}/reject",
    response_model=StudentRegistrationOut,
)
def reject_student_registration(
    registration_id: int,
    payload: StudentRejectIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    signup = db.get(StudentSignup, registration_id)
    if signup is None or signup.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="注册申请不存在")
    if signup.status == "REJECTED":
        raise HTTPException(status_code=409, detail="该申请已审核，不能重复操作")
    if signup.roster_joined:
        raise HTTPException(status_code=409, detail="已加入花名册的申请不能驳回")

    now = datetime.now(timezone.utc)
    signup.status = "REJECTED"
    signup.reviewed_by = admin.id
    signup.reviewed_at = now
    signup.reject_reason = (payload.reason or "").strip() or None
    signup.updated_at = now

    if signup.user_id is not None:
        user = db.get(User, signup.user_id)
        if user is not None:
            user.is_active = False
        student = db.scalar(select(Student).where(Student.user_id == signup.user_id))
        if student is not None:
            student.status = "REJECTED"
            student.reviewed_by = admin.id
            student.reviewed_at = now
            student.reject_reason = signup.reject_reason
            student.updated_at = now

    db.commit()
    db.refresh(signup)
    return _registration_out(db, signup)

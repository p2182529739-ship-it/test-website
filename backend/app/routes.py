from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from .admin_access import (
    admin_to_out,
    get_active_department,
    has_approved_supervisory_admin,
    load_admin_profile,
    require_approved_admin,
    require_supervisory_admin,
)
from .db import get_db
from .models import Admin, User
from .org_models import ClassRoom, Student
from .schemas import (
    AdminCreateRequest,
    AdminOut,
    AdminPrivilegeUpdate,
    AdminRegisterRequest,
    AdminRejectRequest,
    RegisterRequest,
    LoginRequest,
    StudentRegisterOut,
    UserOut,
    TokenOut,
)
from .security import hash_password, verify_password, create_access_token, current_user, require_admin

router = APIRouter()

ADMIN_STATUSES = {"PENDING", "APPROVED", "REJECTED"}


@router.post("/auth/register", response_model=StudentRegisterOut, status_code=201)
def register(data: RegisterRequest, db: Session = Depends(get_db)):
    """Student self-register: write student_signups; default auto-pass into students (roster later)."""
    from .config import settings
    from .roster_models import RosterStudent
    from .student_signup_models import StudentSignup
    from .student_signup_service import sync_signup_to_student

    phone = data.phone
    id_card = data.id_card
    email = f"{phone}@students.example.com"
    org_id = 1
    classroom = db.get(ClassRoom, data.class_id)
    if classroom is None or classroom.org_id != org_id:
        raise HTTPException(status_code=422, detail="班级不存在")

    from .class_membership import set_student_class_membership

    # Roster is optional at register time; only block if already claimed by another account.
    roster = db.scalar(
        select(RosterStudent).where(
            RosterStudent.org_id == org_id,
            RosterStudent.id_card == id_card,
        )
    )
    if roster is not None and roster.claimed_user_id is not None:
        raise HTTPException(status_code=409, detail="该身份证号已完成注册，请直接登录")

    now = datetime.now(timezone.utc)
    password_hash = hash_password(data.password)

    # Legacy admin-created students often have phone but no id_card: allow completing
    # self-registration (bind id_card, reset password, queue signup for roster join).
    legacy = db.scalar(select(Student).where(Student.phone == phone))
    if legacy is not None and not (legacy.id_card or "").strip():
        taken = db.scalar(
            select(Student.id).where(Student.id_card == id_card, Student.id != legacy.id).limit(1)
        )
        if taken is not None:
            raise HTTPException(status_code=409, detail="身份证号已被注册")
        legacy_user = db.get(User, legacy.user_id)
        if legacy_user is None or legacy_user.org_id != org_id or legacy_user.role != "student":
            raise HTTPException(status_code=409, detail="手机号已被注册为登录账号，请直接登录")

        legacy_user.password_hash = password_hash
        legacy_user.is_active = True
        legacy_user.username = phone
        legacy_user.email = email
        legacy.real_name = data.real_name
        legacy.id_card = id_card
        legacy.class_id = classroom.id
        legacy.status = "APPROVED"
        legacy.updated_at = now
        set_student_class_membership(db, user_id=legacy_user.id, class_id=classroom.id)

        signup = db.scalar(
            select(StudentSignup).where(
                StudentSignup.org_id == org_id,
                or_(StudentSignup.id_card == id_card, StudentSignup.user_id == legacy_user.id),
            )
        )
        if signup is None:
            signup = StudentSignup(
                org_id=org_id,
                real_name=data.real_name,
                phone=phone,
                id_card=id_card,
                class_id=classroom.id,
                password_hash=password_hash,
                status="APPROVED",
                user_id=legacy_user.id,
                auto_approved=True,
                roster_joined=False,
                created_at=now,
                updated_at=now,
            )
            db.add(signup)
        else:
            signup.real_name = data.real_name
            signup.phone = phone
            signup.id_card = id_card
            signup.class_id = classroom.id
            signup.password_hash = password_hash
            signup.status = "APPROVED"
            signup.user_id = legacy_user.id
            signup.auto_approved = True
            signup.roster_joined = False
            signup.reject_reason = None
            signup.updated_at = now
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
            raise HTTPException(status_code=409, detail="手机号或身份证号已被注册，请直接登录")
        db.refresh(legacy_user)
        db.refresh(signup)
        return StudentRegisterOut(
            id=legacy_user.id,
            username=legacy_user.username,
            email=legacy_user.email,
            role=legacy_user.role,
            org_id=legacy_user.org_id,
            is_active=legacy_user.is_active,
            signup_id=signup.id,
            status=signup.status,
        )

    if db.scalar(select(User).where(or_(User.username == phone, User.email == email))):
        raise HTTPException(status_code=409, detail="手机号已被注册为登录账号，请直接登录")
    if db.scalar(
        select(Student).where(or_(Student.phone == phone, Student.id_card == id_card))
    ):
        raise HTTPException(status_code=409, detail="手机号或身份证号已被注册，请直接登录")

    existing = db.scalar(
        select(StudentSignup).where(
            StudentSignup.org_id == org_id, StudentSignup.id_card == id_card
        )
    )
    if existing is not None and existing.status == "APPROVED":
        raise HTTPException(status_code=409, detail="该身份证号已完成注册，请直接登录")
    if existing is not None and existing.status == "PENDING":
        raise HTTPException(status_code=409, detail="该身份证号已有待审核注册申请")

    phone_conflict = db.scalar(
        select(StudentSignup).where(
            StudentSignup.org_id == org_id,
            StudentSignup.phone == phone,
            StudentSignup.status.in_(("PENDING", "APPROVED")),
        )
    )
    if phone_conflict is not None and (existing is None or phone_conflict.id != existing.id):
        raise HTTPException(status_code=409, detail="手机号已被注册，请直接登录")

    if existing is not None and existing.status == "REJECTED":
        signup = existing
        signup.real_name = data.real_name
        signup.phone = phone
        signup.class_id = classroom.id
        signup.password_hash = password_hash
        signup.status = "PENDING"
        signup.user_id = None
        signup.reviewed_by = None
        signup.reviewed_at = None
        signup.reject_reason = None
        signup.auto_approved = False
        signup.roster_joined = False
        signup.updated_at = now
    else:
        signup = StudentSignup(
            org_id=org_id,
            real_name=data.real_name,
            phone=phone,
            id_card=id_card,
            class_id=classroom.id,
            password_hash=password_hash,
            status="PENDING",
            created_at=now,
            updated_at=now,
        )
        db.add(signup)
    db.flush()

    user = None
    if not settings.student_registration_require_review:
        user = sync_signup_to_student(db, signup, auto=True)

    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="手机号或身份证号已被注册，请直接登录")

    if user is not None:
        db.refresh(user)
        return StudentRegisterOut(
            id=user.id,
            username=user.username,
            email=user.email,
            role=user.role,
            org_id=user.org_id,
            is_active=user.is_active,
            signup_id=signup.id,
            status=signup.status,
        )
    db.refresh(signup)
    return StudentRegisterOut(
        id=signup.id,
        username=phone,
        email=email,
        role="student",
        org_id=org_id,
        is_active=False,
        signup_id=signup.id,
        status=signup.status,
    )


@router.post("/auth/register/admin", response_model=AdminOut, status_code=201)
def register_admin(data: AdminRegisterRequest, db: Session = Depends(get_db)):
    """Register an administrator; always pending when a supervisory admin exists."""
    account = data.account.strip()
    email = f"{account}@admins.example.com"
    org_id = 1
    dept = get_active_department(db, data.department_id)

    if db.scalar(select(User).where(or_(User.username == account, User.email == email))):
        raise HTTPException(status_code=409, detail="账号已存在")
    if db.scalar(
        select(Admin).where(or_(Admin.account == account, Admin.phone == data.phone, Admin.id_card == data.id_card))
    ):
        raise HTTPException(status_code=409, detail="账号、手机号或身份证号已被注册")

    # Cold start only when no approved supervisory admin exists yet.
    bootstrap = not has_approved_supervisory_admin(db, org_id)
    if bootstrap and not dept.is_supervisory:
        raise HTTPException(status_code=422, detail="系统初始化时请选择主管部门")
    status = "APPROVED" if bootstrap else "PENDING"
    user = User(
        username=account,
        email=email,
        password_hash=hash_password(data.password),
        role="admin",
        org_id=org_id,
        is_active=bootstrap,
    )
    db.add(user)
    db.flush()
    admin = Admin(
        user_id=user.id,
        account=account,
        real_name=data.real_name,
        phone=data.phone,
        id_card=data.id_card,
        department_id=dept.id,
        status=status,
        reviewed_at=datetime.now(timezone.utc) if bootstrap else None,
    )
    db.add(admin)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="账号、手机号或身份证号已被注册")
    admin = db.scalar(
        select(Admin)
        .options(joinedload(Admin.department), joinedload(Admin.user))
        .where(Admin.id == admin.id)
    )
    return admin_to_out(admin)


@router.post("/auth/login", response_model=TokenOut)
def login(data: LoginRequest, db: Session = Depends(get_db)):
    """Students log in with phone (users.username); also accept id_card / legacy student_no."""
    account = data.username.strip()
    user = db.scalar(select(User).where(User.username == account))
    if user is None:
        # Resolve student by phone / id_card / legacy student_no, then use that user.
        needle = account.upper()
        student_hit = db.scalar(
            select(Student).where(
                or_(
                    Student.phone == account,
                    Student.id_card == needle,
                    Student.student_no == account,
                )
            )
        )
        if student_hit is not None:
            user = db.get(User, student_hit.user_id)
    if not user or not verify_password(data.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    if not user.is_active:
        admin = db.scalar(select(Admin).where(Admin.user_id == user.id))
        if admin is not None:
            if admin.status == "PENDING":
                raise HTTPException(status_code=403, detail="管理员账号待审核")
            if admin.status == "REJECTED":
                raise HTTPException(status_code=403, detail="注册未通过审核")
        student = db.scalar(select(Student).where(Student.user_id == user.id))
        if student is not None:
            if student.status == "PENDING":
                raise HTTPException(status_code=403, detail="学生账号待审核")
            if student.status == "REJECTED":
                raise HTTPException(status_code=403, detail="注册未通过审核")
        raise HTTPException(status_code=401, detail="Invalid credentials")
    from .presence import touch_last_seen

    touch_last_seen(db, user, force=True)
    return TokenOut(access_token=create_access_token(user))


@router.post("/me/heartbeat")
def me_heartbeat(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Keep student presence fresh while the SPA is open."""
    from .presence import ONLINE_WINDOW, touch_last_seen

    touch_last_seen(db, user)
    return {
        "ok": True,
        "role": user.role,
        "online_window_seconds": int(ONLINE_WINDOW.total_seconds()),
    }


@router.get("/users/me", response_model=UserOut)
def me(user: User = Depends(current_user), db: Session = Depends(get_db)):
    is_supervisory = False
    department_name = None
    if user.role == "admin":
        profile = load_admin_profile(db, user.id)
        if profile and profile.department:
            is_supervisory = bool(profile.department.is_supervisory)
            department_name = profile.department.name
    return UserOut(
        id=user.id,
        username=user.username,
        email=user.email,
        role=user.role,
        org_id=user.org_id,
        is_active=user.is_active,
        is_supervisory=is_supervisory,
        department_name=department_name,
    )


@router.get("/admin/overview")
def admin_overview(admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    from datetime import datetime, timezone

    from sqlalchemy import func, or_, select

    from .attempt_models import AttemptAnswer, ExamAttempt
    from .exam_models import Exam, ExamQuestion
    from .exam_runtime import compute_runtime_status
    from .org_models import ClassChangeRequest
    from .question_models import Question

    profile = load_admin_profile(db, admin.id)
    is_supervisory = bool(profile and profile.department and profile.department.is_supervisory)

    pending_registrations = 0
    if is_supervisory:
        pending_registrations = (
            db.scalar(
                select(func.count())
                .select_from(Admin)
                .join(User, User.id == Admin.user_id)
                .where(User.org_id == admin.org_id, Admin.status == "PENDING")
            )
            or 0
        )

    pending_class_changes = (
        db.scalar(
            select(func.count())
            .select_from(ClassChangeRequest)
            .join(User, User.id == ClassChangeRequest.user_id)
            .where(User.org_id == admin.org_id, ClassChangeRequest.status == "PENDING")
        )
        or 0
    )

    from .student_signup_models import StudentSignup

    pending_student_registrations = (
        db.scalar(
            select(func.count())
            .select_from(StudentSignup)
            .where(
                StudentSignup.org_id == admin.org_id,
                StudentSignup.roster_joined.is_(False),
                StudentSignup.status != "REJECTED",
            )
        )
        or 0
    )

    exams = db.scalars(
        select(Exam).where(Exam.org_id == admin.org_id, Exam.deleted_at.is_(None))
    ).all()
    ongoing_exams = 0
    unpublished_scores = 0
    now = datetime.now(timezone.utc)
    for exam in exams:
        runtime = compute_runtime_status(exam, now)
        if runtime == "ONGOING":
            ongoing_exams += 1
        if (
            exam.status == "PUBLISHED"
            and runtime in ("ENDED", "ARCHIVED", "ONGOING")
            and not bool(getattr(exam, "scores_published", False))
            and runtime != "SCHEDULED"
        ):
            if runtime in ("ENDED", "ARCHIVED"):
                unpublished_scores += 1

    # Exams that still have unscored short-answer / programming rows.
    pending_grading_exams = 0
    published_ids = [exam.id for exam in exams if exam.status == "PUBLISHED"]
    if published_ids:
        manual_types = ("SHORT_ANSWER", "PROGRAMMING")
        for exam_id in published_ids:
            link_ids = list(
                db.scalars(
                    select(ExamQuestion.id)
                    .join(Question, Question.id == ExamQuestion.question_id)
                    .where(
                        ExamQuestion.exam_id == exam_id,
                        Question.type.in_(manual_types),
                    )
                ).all()
            )
            if not link_ids:
                continue
            pending = db.scalar(
                select(func.count())
                .select_from(AttemptAnswer)
                .join(ExamAttempt, ExamAttempt.id == AttemptAnswer.attempt_id)
                .where(
                    ExamAttempt.exam_id == exam_id,
                    ExamAttempt.status.in_(("SUBMITTED", "TIMED_OUT")),
                    AttemptAnswer.exam_question_id.in_(link_ids),
                    AttemptAnswer.earned_score.is_(None),
                )
            ) or 0
            if pending:
                pending_grading_exams += 1

    return {
        "message": "Admin access granted",
        "username": admin.username,
        "is_supervisory": is_supervisory,
        "department_name": profile.department.name if profile and profile.department else None,
        "todos": {
            "pending_registrations": pending_registrations,
            "pending_student_registrations": pending_student_registrations,
            "pending_class_changes": pending_class_changes,
            "pending_grading_exams": pending_grading_exams,
            "ongoing_exams": ongoing_exams,
            "unpublished_scores": unpublished_scores,
        },
    }


@router.get("/admin/monitor/metrics")
def admin_monitor_metrics(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Lightweight live counters for the admin data overview monitor."""
    from datetime import datetime, timezone

    from sqlalchemy import func, select

    from .attempt_models import ExamAttempt
    from .exam_models import Exam
    from .exam_runtime import compute_runtime_status
    from .org_models import ClassRoom, Student
    from .presence import ONLINE_WINDOW, online_since
    from .question_models import Question
    from .roster_models import RosterStudent

    now = datetime.now(timezone.utc)
    since = online_since(now)

    online_students = (
        db.scalar(
            select(func.count())
            .select_from(User)
            .where(
                User.org_id == admin.org_id,
                User.role == "student",
                User.is_active.is_(True),
                User.last_seen_at.is_not(None),
                User.last_seen_at >= since,
            )
        )
        or 0
    )
    registered_students = (
        db.scalar(
            select(func.count())
            .select_from(Student)
            .join(User, User.id == Student.user_id)
            .where(User.org_id == admin.org_id, Student.status == "APPROVED")
        )
        or 0
    )
    # Fallback if status filter too strict on legacy rows.
    if registered_students == 0:
        registered_students = (
            db.scalar(
                select(func.count())
                .select_from(User)
                .where(User.org_id == admin.org_id, User.role == "student", User.is_active.is_(True))
            )
            or 0
        )

    roster_students = (
        db.scalar(
            select(func.count())
            .select_from(RosterStudent)
            .where(RosterStudent.org_id == admin.org_id)
        )
        or 0
    )
    questions = (
        db.scalar(select(func.count()).select_from(Question).where(Question.deleted_at.is_(None)))
        or 0
    )
    exams = db.scalars(
        select(Exam).where(Exam.org_id == admin.org_id, Exam.deleted_at.is_(None))
    ).all()
    exams_total = len(exams)
    exams_published = sum(1 for exam in exams if exam.status == "PUBLISHED")
    exams_draft = sum(1 for exam in exams if exam.status == "DRAFT")
    ongoing_exams = sum(1 for exam in exams if compute_runtime_status(exam, now) == "ONGOING")
    classes = (
        db.scalar(
            select(func.count()).select_from(ClassRoom).where(ClassRoom.org_id == admin.org_id)
        )
        or 0
    )
    in_progress_attempts = (
        db.scalar(
            select(func.count())
            .select_from(ExamAttempt)
            .join(Exam, Exam.id == ExamAttempt.exam_id)
            .where(
                Exam.org_id == admin.org_id,
                Exam.deleted_at.is_(None),
                ExamAttempt.status == "IN_PROGRESS",
            )
        )
        or 0
    )

    return {
        "generated_at": now.isoformat(),
        "online_window_seconds": int(ONLINE_WINDOW.total_seconds()),
        "online_students": int(online_students),
        "registered_students": int(registered_students),
        "roster_students": int(roster_students),
        "questions": int(questions),
        "exams": int(exams_total),
        "exams_published": int(exams_published),
        "exams_draft": int(exams_draft),
        "ongoing_exams": int(ongoing_exams),
        "classes": int(classes),
        "in_progress_attempts": int(in_progress_attempts),
    }


@router.get("/admin/admin-registrations", response_model=list[AdminOut])
def list_admin_registrations(
    status: str | None = Query(default="PENDING"),
    db: Session = Depends(get_db),
    reviewer: User = Depends(require_admin),
):
    require_supervisory_admin(db, reviewer)
    query = (
        select(Admin)
        .options(joinedload(Admin.department), joinedload(Admin.user))
        .join(User, User.id == Admin.user_id)
        .where(User.org_id == reviewer.org_id)
        .order_by(Admin.created_at.desc(), Admin.id.desc())
    )
    if status:
        if status not in ADMIN_STATUSES:
            raise HTTPException(status_code=422, detail="无效的审核状态")
        query = query.where(Admin.status == status)
    return [admin_to_out(row) for row in db.scalars(query).unique().all()]


@router.post("/admin/admin-registrations/{admin_id}/approve", response_model=AdminOut)
def approve_admin_registration(
    admin_id: int,
    db: Session = Depends(get_db),
    reviewer: User = Depends(require_admin),
):
    require_supervisory_admin(db, reviewer)
    admin = db.scalar(
        select(Admin)
        .options(joinedload(Admin.department), joinedload(Admin.user))
        .where(Admin.id == admin_id)
    )
    if admin is None:
        raise HTTPException(status_code=404, detail="注册申请不存在")
    user = admin.user
    if user is None or user.org_id != reviewer.org_id:
        raise HTTPException(status_code=404, detail="注册申请不存在")
    if admin.user_id == reviewer.id:
        raise HTTPException(status_code=400, detail="不能审核自己的注册申请")
    if admin.status != "PENDING":
        raise HTTPException(status_code=409, detail="该申请已审核，不能重复操作")

    admin.status = "APPROVED"
    admin.reviewed_by = reviewer.id
    admin.reviewed_at = datetime.now(timezone.utc)
    admin.reject_reason = None
    user.is_active = True
    db.commit()
    db.refresh(admin)
    return admin_to_out(admin)


@router.post("/admin/admin-registrations/{admin_id}/reject", response_model=AdminOut)
def reject_admin_registration(
    admin_id: int,
    body: AdminRejectRequest = AdminRejectRequest(),
    db: Session = Depends(get_db),
    reviewer: User = Depends(require_admin),
):
    require_supervisory_admin(db, reviewer)
    admin = db.scalar(
        select(Admin)
        .options(joinedload(Admin.department), joinedload(Admin.user))
        .where(Admin.id == admin_id)
    )
    if admin is None:
        raise HTTPException(status_code=404, detail="注册申请不存在")
    user = admin.user
    if user is None or user.org_id != reviewer.org_id:
        raise HTTPException(status_code=404, detail="注册申请不存在")
    if admin.user_id == reviewer.id:
        raise HTTPException(status_code=400, detail="不能审核自己的注册申请")
    if admin.status != "PENDING":
        raise HTTPException(status_code=409, detail="该申请已审核，不能重复操作")

    reason = body.reason.strip() if body.reason else None
    admin.status = "REJECTED"
    admin.reviewed_by = reviewer.id
    admin.reviewed_at = datetime.now(timezone.utc)
    admin.reject_reason = reason
    user.is_active = False
    db.commit()
    db.refresh(admin)
    return admin_to_out(admin)


@router.get("/admin/admins", response_model=list[AdminOut])
def list_admins(
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
):
    """Supervisory admins list all org admins for privilege management."""
    require_supervisory_admin(db, actor)
    rows = db.scalars(
        select(Admin)
        .options(joinedload(Admin.department), joinedload(Admin.user))
        .join(User, User.id == Admin.user_id)
        .where(
            User.org_id == actor.org_id,
            Admin.hide_from_ui.is_(False),
        )
        .order_by(Admin.id.asc())
    ).unique().all()
    return [admin_to_out(row) for row in rows]


@router.post("/admin/admins", response_model=AdminOut, status_code=201)
def create_admin_account(
    data: AdminCreateRequest,
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
):
    """Supervisory admin creates a non-supervisory admin (already approved)."""
    require_supervisory_admin(db, actor)
    dept = get_active_department(db, data.department_id)
    if dept.is_supervisory:
        raise HTTPException(status_code=403, detail="不能通过此接口创建主管部门管理员")

    account = data.account.strip()
    email = f"{account}@admins.example.com"
    if db.scalar(select(User).where(or_(User.username == account, User.email == email))):
        raise HTTPException(status_code=409, detail="账号已存在")
    if db.scalar(
        select(Admin).where(or_(Admin.account == account, Admin.phone == data.phone, Admin.id_card == data.id_card))
    ):
        raise HTTPException(status_code=409, detail="账号、手机号或身份证号已被注册")

    user = User(
        username=account,
        email=email,
        password_hash=hash_password(data.password),
        role="admin",
        org_id=actor.org_id,
        is_active=True,
    )
    db.add(user)
    db.flush()
    admin = Admin(
        user_id=user.id,
        account=account,
        real_name=data.real_name,
        phone=data.phone,
        id_card=data.id_card,
        department_id=dept.id,
        status="APPROVED",
        reviewed_by=actor.id,
        reviewed_at=datetime.now(timezone.utc),
    )
    db.add(admin)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="账号、手机号或身份证号已被注册")
    admin = db.scalar(
        select(Admin)
        .options(joinedload(Admin.department), joinedload(Admin.user))
        .where(Admin.id == admin.id)
    )
    return admin_to_out(admin)


@router.patch("/admin/admins/{admin_id}/privilege", response_model=AdminOut)
def update_admin_privilege(
    admin_id: int,
    body: AdminPrivilegeUpdate,
    db: Session = Depends(get_db),
    actor: User = Depends(require_admin),
):
    """Enable/disable non-supervisory admin login privilege."""
    require_supervisory_admin(db, actor)
    admin = db.scalar(
        select(Admin)
        .options(joinedload(Admin.department), joinedload(Admin.user))
        .where(Admin.id == admin_id)
    )
    if admin is None or admin.user is None or admin.user.org_id != actor.org_id:
        raise HTTPException(status_code=404, detail="管理员不存在")
    if admin.user_id == actor.id:
        raise HTTPException(status_code=400, detail="不能修改自己的权限状态")
    if admin.department and admin.department.is_supervisory:
        raise HTTPException(status_code=403, detail="不能调整主管部门管理员权限")
    if admin.status != "APPROVED":
        raise HTTPException(status_code=409, detail="仅可调整已通过审核的管理员权限")

    admin.user.is_active = body.is_active
    db.commit()
    db.refresh(admin)
    return admin_to_out(admin)

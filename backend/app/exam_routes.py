"""Exam management API. Students can only access published exams."""
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, delete, or_, select
from sqlalchemy.orm import Session

from .archive import archive_due_exams, maybe_archive_exam
from .category_routes import collect_descendant_category_ids, require_categories
from .db import get_db
from .exam_access import as_aware, ensure_exam_schedule
from .exam_models import Exam, ExamAssignee, ExamCategoryLink, ExamParticipant, ExamQuestion
from .exam_runtime import exam_to_out
from .exam_schemas import (
    ExamAssigneeIn,
    ExamAssigneeOut,
    ExamCreate,
    ExamOut,
    ExamPage,
    ExamPatch,
    ExamParticipantOut,
    ExamSittingCreate,
    ExamStatus,
    RuntimeStatus,
)
from .models import User
from .org_models import ClassMember, ClassRoom
from .recycle_routes import BatchFailure, BatchIdsIn, BatchResult, soft_delete_exam
from .security import current_user, require_admin

router = APIRouter(tags=["exams"])


def get_exam_or_404(db: Session, exam_id: int) -> Exam:
    exam = db.get(Exam, exam_id)
    if exam is None or exam.deleted_at is not None:
        raise HTTPException(status_code=404, detail="Exam not found")
    return exam


def ensure_draft(exam: Exam) -> None:
    if exam.status != "DRAFT":
        raise HTTPException(status_code=409, detail="Only draft exams can be modified or deleted")


def ensure_same_org(exam: Exam, user: User) -> None:
    if exam.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Exam not found")


def replace_exam_categories(db: Session, *, exam_id: int, category_ids: list[int]) -> None:
    require_categories(db, category_ids)
    db.execute(delete(ExamCategoryLink).where(ExamCategoryLink.exam_id == exam_id))
    for cid in sorted(set(category_ids)):
        db.add(ExamCategoryLink(exam_id=exam_id, category_id=cid))


def next_sitting_label(db: Session, *, root_id: int, starts_at: datetime | None) -> str:
    """Generate YYYYMMDD-NN label unique within the paper family for that calendar day."""
    day = as_aware(starts_at) or datetime.now(timezone.utc)
    prefix = day.strftime("%Y%m%d")
    existing = db.scalars(
        select(Exam.sitting_label).where(
            Exam.deleted_at.is_(None),
            or_(Exam.root_exam_id == root_id, Exam.id == root_id),
            Exam.sitting_label.is_not(None),
            Exam.sitting_label.like(f"{prefix}-%"),
        )
    ).all()
    max_seq = 0
    for label in existing:
        if not label or "-" not in label:
            continue
        try:
            max_seq = max(max_seq, int(label.rsplit("-", 1)[-1]))
        except ValueError:
            continue
    return f"{prefix}-{max_seq + 1:02d}"


def copy_exam_questions(db: Session, *, source_id: int, target_id: int) -> None:
    questions = db.scalars(
        select(ExamQuestion).where(ExamQuestion.exam_id == source_id).order_by(ExamQuestion.position)
    ).all()
    for row in questions:
        db.add(
            ExamQuestion(
                exam_id=target_id,
                question_id=row.question_id,
                position=row.position,
                score=row.score,
            )
        )


def set_exam_assignees(
    db: Session,
    *,
    exam_id: int,
    org_id: int,
    user_ids: list[int],
    class_ids: list[int],
) -> None:
    user_ids = sorted(set(user_ids))
    class_ids = sorted(set(class_ids))
    if user_ids:
        students = db.scalars(
            select(User).where(User.id.in_(user_ids), User.role == "student", User.org_id == org_id)
        ).all()
        if len(students) != len(user_ids):
            raise HTTPException(status_code=422, detail="存在无效或非本组织学生")
    if class_ids:
        rooms = db.scalars(
            select(ClassRoom).where(ClassRoom.id.in_(class_ids), ClassRoom.org_id == org_id)
        ).all()
        if len(rooms) != len(class_ids):
            raise HTTPException(status_code=422, detail="存在无效或非本组织班级")

    existing = db.scalars(select(ExamAssignee).where(ExamAssignee.exam_id == exam_id)).all()
    for row in existing:
        db.delete(row)
    db.flush()
    now = datetime.now(timezone.utc)
    for user_id in user_ids:
        db.add(ExamAssignee(exam_id=exam_id, user_id=user_id, class_id=None, created_at=now))
    for class_id in class_ids:
        db.add(ExamAssignee(exam_id=exam_id, user_id=None, class_id=class_id, created_at=now))


@router.post("/exams", response_model=ExamOut, status_code=201)
def create_exam(
    payload: ExamCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    exam = Exam(
        title=payload.title.strip(),
        description=payload.description,
        duration_minutes=payload.duration_minutes,
        starts_at=as_aware(payload.starts_at),
        ends_at=as_aware(payload.ends_at),
        status="DRAFT",
        creation_mode="ORIGINAL",
        scores_published=bool(payload.scores_published),
        focus_leave_limit=payload.focus_leave_limit,
        org_id=admin.org_id,
        created_by=admin.id,
    )
    ensure_exam_schedule(exam)
    db.add(exam)
    db.flush()
    exam.root_exam_id = exam.id
    if payload.category_ids:
        replace_exam_categories(db, exam_id=exam.id, category_ids=payload.category_ids)
    db.commit()
    db.refresh(exam)
    return exam_to_out(exam, db)


@router.post("/admin/exams/archive-due")
def run_archive_due(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Scan and archive exams past ends_at + archive_after_days."""
    count = archive_due_exams(db, org_id=admin.org_id)
    return {"archived": count}


@router.get("/exams", response_model=ExamPage)
def list_exams(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: ExamStatus | None = Query(default=None, alias="status"),
    runtime_status: RuntimeStatus | None = Query(default=None),
    archive_status: str | None = Query(default=None, pattern="^(ACTIVE|ARCHIVED)$"),
    keyword: str | None = Query(default=None, max_length=100),
    category_id: int | None = Query(default=None, gt=0),
    root_exam_id: int | None = Query(default=None, gt=0),
    class_id: int | None = Query(default=None, gt=0),
    group_by: str | None = Query(default=None, pattern="^root$"),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    archive_due_exams(db, org_id=user.org_id)
    now = datetime.now(timezone.utc)
    stmt = select(Exam).where(Exam.org_id == user.org_id, Exam.deleted_at.is_(None))
    if user.role != "admin":
        stmt = stmt.where(Exam.status == "PUBLISHED", Exam.archive_status == "ACTIVE")
        # Snapshot participants, org-open exams, or still-open exams for live class assignees.
        assigned_ids = select(ExamParticipant.exam_id).where(ExamParticipant.user_id == user.id)
        open_ids = select(Exam.id).where(
            Exam.org_id == user.org_id,
            Exam.status == "PUBLISHED",
            ~Exam.id.in_(select(ExamParticipant.exam_id).distinct()),
        )
        live_class_ids = (
            select(ExamAssignee.exam_id)
            .join(ClassMember, ClassMember.class_id == ExamAssignee.class_id)
            .where(
                ClassMember.user_id == user.id,
                ExamAssignee.class_id.is_not(None),
            )
        )
        live_class_open = and_(
            Exam.id.in_(live_class_ids),
            or_(Exam.ends_at.is_(None), Exam.ends_at > now),
        )
        stmt = stmt.where(or_(Exam.id.in_(assigned_ids), Exam.id.in_(open_ids), live_class_open))
    elif status_filter:
        stmt = stmt.where(Exam.status == status_filter)
    if user.role == "admin" and archive_status:
        stmt = stmt.where(Exam.archive_status == archive_status)
    if user.role == "admin" and runtime_status:
        if runtime_status == "DRAFT":
            stmt = stmt.where(Exam.status == "DRAFT", Exam.archive_status == "ACTIVE")
        elif runtime_status == "ARCHIVED":
            stmt = stmt.where(Exam.archive_status == "ARCHIVED")
        elif runtime_status == "SCHEDULED":
            stmt = stmt.where(
                Exam.status == "PUBLISHED",
                Exam.archive_status == "ACTIVE",
                Exam.starts_at.is_not(None),
                Exam.starts_at > now,
            )
        elif runtime_status == "ENDED":
            stmt = stmt.where(
                Exam.status == "PUBLISHED",
                Exam.archive_status == "ACTIVE",
                Exam.ends_at.is_not(None),
                Exam.ends_at < now,
            )
        elif runtime_status == "ONGOING":
            stmt = stmt.where(
                Exam.status == "PUBLISHED",
                Exam.archive_status == "ACTIVE",
                or_(Exam.starts_at.is_(None), Exam.starts_at <= now),
                or_(Exam.ends_at.is_(None), Exam.ends_at >= now),
            )

    if keyword:
        stmt = stmt.where(
            or_(
                Exam.title.ilike(f"%{keyword}%"),
                Exam.description.ilike(f"%{keyword}%"),
            )
        )

    if user.role == "admin" and category_id is not None:
        cat_ids = collect_descendant_category_ids(db, category_id)
        linked = select(ExamCategoryLink.exam_id).where(ExamCategoryLink.category_id.in_(cat_ids))
        stmt = stmt.where(Exam.id.in_(linked))

    if user.role == "admin" and root_exam_id is not None:
        stmt = stmt.where(
            or_(Exam.root_exam_id == root_exam_id, Exam.id == root_exam_id)
        )

    if user.role == "admin" and class_id is not None:
        room = db.get(ClassRoom, class_id)
        if room is None or room.org_id != user.org_id:
            raise HTTPException(status_code=422, detail="班级不存在")
        via_assignee = select(ExamAssignee.exam_id).where(ExamAssignee.class_id == class_id)
        via_participant = select(ExamParticipant.exam_id).where(ExamParticipant.class_id == class_id)
        stmt = stmt.where(or_(Exam.id.in_(via_assignee), Exam.id.in_(via_participant)))

    # Admin paper-family view: one row per root (latest exam as representative).
    if user.role == "admin" and group_by == "root" and root_exam_id is None:
        all_rows = db.scalars(stmt.order_by(Exam.id.desc())).all()
        by_root: dict[int, Exam] = {}
        for row in all_rows:
            rid = row.root_exam_id or row.id
            if rid not in by_root:
                by_root[rid] = row
        grouped = list(by_root.values())
        total = len(grouped)
        start = (page - 1) * page_size
        items = grouped[start : start + page_size]
    else:
        total = len(db.scalars(stmt).all())
        items = db.scalars(
            stmt.order_by(Exam.id.desc()).offset((page - 1) * page_size).limit(page_size)
        ).all()
    return {
        "items": [exam_to_out(item, db) for item in items],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.get("/exams/{exam_id}", response_model=ExamOut)
def exam_detail(
    exam_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    exam = get_exam_or_404(db, exam_id)
    if exam.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Exam not found")
    if maybe_archive_exam(exam):
        db.commit()
        db.refresh(exam)
    if user.role != "admin" and exam.status != "PUBLISHED":
        raise HTTPException(status_code=404, detail="Exam not found")
    if user.role != "admin" and exam.archive_status == "ARCHIVED":
        # Students may still open the exam shell for score history, but paper
        # endpoints separately enforce student_paper_visible.
        pass
    if exam.root_exam_id is None and user.role == "admin":
        exam.root_exam_id = exam.id
        db.commit()
        db.refresh(exam)
    return exam_to_out(exam, db)


@router.post("/admin/exams/{exam_id}/clone", response_model=ExamOut, status_code=201)
def clone_exam(
    exam_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Copy paper into a new editable DRAFT (may diverge). Title gets （副本）."""
    source = get_exam_or_404(db, exam_id)
    ensure_same_org(source, admin)

    title = source.title.strip()
    if not title.endswith("（副本）"):
        title = f"{title}（副本）"
    if len(title) > 255:
        title = title[:255]

    # Clone starts a new paper family so sittings of the copy do not mix with the source.
    clone = Exam(
        title=title,
        description=source.description,
        duration_minutes=source.duration_minutes,
        status="DRAFT",
        creation_mode="CLONE",
        org_id=admin.org_id,
        starts_at=None,
        ends_at=None,
        archive_status="ACTIVE",
        student_paper_visible=bool(source.student_paper_visible),
        scores_published=False,
        source_exam_id=source.id,
        root_exam_id=None,
        created_by=admin.id,
    )
    db.add(clone)
    db.flush()
    clone.root_exam_id = clone.id
    copy_exam_questions(db, source_id=source.id, target_id=clone.id)

    cat_ids = list(
        db.scalars(
            select(ExamCategoryLink.category_id).where(ExamCategoryLink.exam_id == source.id)
        ).all()
    )
    if cat_ids:
        replace_exam_categories(db, exam_id=clone.id, category_ids=cat_ids)

    if source.root_exam_id is None:
        source.root_exam_id = source.id

    db.commit()
    db.refresh(clone)
    return exam_to_out(clone, db)


@router.post("/admin/exams/{exam_id}/sittings", response_model=ExamOut, status_code=201)
def create_sitting(
    exam_id: int,
    payload: ExamSittingCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Same-paper sitting: copy questions, set window/roster; title unchanged."""
    source = get_exam_or_404(db, exam_id)
    ensure_same_org(source, admin)
    if source.status != "PUBLISHED" and source.creation_mode != "SITTING":
        # Allow from any family member that already has questions (draft sitting of published paper).
        q_count = db.scalar(
            select(ExamQuestion.id).where(ExamQuestion.exam_id == source.id).limit(1)
        )
        if q_count is None:
            raise HTTPException(status_code=409, detail="源考试尚无题目，无法开新场次")

    root_id = source.root_exam_id or source.id
    if source.root_exam_id is None:
        source.root_exam_id = source.id

    starts = as_aware(payload.starts_at)
    ends = as_aware(payload.ends_at)
    label = next_sitting_label(db, root_id=root_id, starts_at=starts)

    sitting = Exam(
        title=source.title.strip()[:255],
        description=source.description,
        duration_minutes=source.duration_minutes,
        status="DRAFT",
        creation_mode="SITTING",
        sitting_label=label,
        org_id=admin.org_id,
        starts_at=starts,
        ends_at=ends,
        archive_status="ACTIVE",
        student_paper_visible=bool(source.student_paper_visible),
        scores_published=False,
        source_exam_id=source.id,
        root_exam_id=root_id,
        created_by=admin.id,
    )
    ensure_exam_schedule(sitting)
    db.add(sitting)
    db.flush()
    copy_exam_questions(db, source_id=source.id, target_id=sitting.id)

    cat_ids = list(
        db.scalars(
            select(ExamCategoryLink.category_id).where(ExamCategoryLink.exam_id == source.id)
        ).all()
    )
    if cat_ids:
        replace_exam_categories(db, exam_id=sitting.id, category_ids=cat_ids)

    if payload.class_ids or payload.user_ids:
        set_exam_assignees(
            db,
            exam_id=sitting.id,
            org_id=admin.org_id,
            user_ids=payload.user_ids,
            class_ids=payload.class_ids,
        )

    db.commit()
    db.refresh(sitting)
    return exam_to_out(sitting, db)


@router.patch("/exams/{exam_id}", response_model=ExamOut)
def patch_exam(
    exam_id: int,
    payload: ExamPatch,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    exam = get_exam_or_404(db, exam_id)
    ensure_same_org(exam, admin)
    changes = payload.model_dump(exclude_unset=True)
    category_ids = changes.pop("category_ids", None) if "category_ids" in changes else None
    # Published exams may only toggle scores_published; content stays locked.
    if exam.status != "DRAFT":
        allowed = {"scores_published", "focus_leave_limit"}
        if set(changes) - allowed or category_ids is not None:
            raise HTTPException(
                status_code=409,
                detail="Only scores_published/focus_leave_limit can be changed on a published exam",
            )
        if "scores_published" in changes and changes["scores_published"] is not None:
            from .grade_projection import mark_exam_grades_published

            exam.scores_published = bool(changes["scores_published"])
            if exam.scores_published:
                mark_exam_grades_published(db, exam.id)
        if "focus_leave_limit" in changes:
            exam.focus_leave_limit = changes["focus_leave_limit"]
        db.commit()
        db.refresh(exam)
        return exam_to_out(exam, db)

    if "title" in changes and changes["title"] is not None:
        changes["title"] = changes["title"].strip()
    if "starts_at" in changes:
        changes["starts_at"] = as_aware(changes["starts_at"])
    if "ends_at" in changes:
        changes["ends_at"] = as_aware(changes["ends_at"])
    for field, value in changes.items():
        setattr(exam, field, value)
    if category_ids is not None:
        replace_exam_categories(db, exam_id=exam.id, category_ids=category_ids)
    if exam.root_exam_id is None:
        exam.root_exam_id = exam.id
    ensure_exam_schedule(exam)
    db.commit()
    db.refresh(exam)
    return exam_to_out(exam, db)


@router.post("/exams/{exam_id}/publish-scores", response_model=ExamOut)
def publish_exam_scores(
    exam_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Mark scores as released so students can see totals and answer details."""
    exam = get_exam_or_404(db, exam_id)
    ensure_same_org(exam, admin)
    if exam.status != "PUBLISHED":
        raise HTTPException(status_code=409, detail="Only published exams can release scores")
    from .grade_projection import mark_exam_grades_published
    from .grade_reconcile import reconcile_exam_grades

    exam.scores_published = True
    # After release: close open attempts, mark ABSENT for roster no-shows (score stays NULL).
    reconcile_exam_grades(db, exam, force=True, only_if_closed=False)
    mark_exam_grades_published(db, exam.id)
    db.commit()
    db.refresh(exam)
    return exam_to_out(exam, db)


@router.post("/exams/batch-delete", response_model=BatchResult)
def batch_delete_exams(
    payload: BatchIdsIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Soft-delete many exams into the recycle bin."""
    if not payload.ids:
        raise HTTPException(status_code=422, detail="ids required")
    if len(payload.ids) > 100:
        raise HTTPException(status_code=422, detail="At most 100 items per batch")

    succeeded: list[int] = []
    failed: list[BatchFailure] = []
    for exam_id in payload.ids:
        try:
            with db.begin_nested():
                exam = get_exam_or_404(db, exam_id)
                ensure_same_org(exam, admin)
                soft_delete_exam(db, exam, admin, commit=False)
            succeeded.append(exam_id)
        except HTTPException as exc:
            failed.append(BatchFailure(id=exam_id, item_type="exam", detail=str(exc.detail)))
    db.commit()
    return BatchResult(succeeded=succeeded, failed=failed)


@router.delete("/exams/{exam_id}", status_code=204)
def delete_exam(
    exam_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Soft-delete: move the exam into the recycle bin (draft or published)."""
    exam = get_exam_or_404(db, exam_id)
    ensure_same_org(exam, admin)
    soft_delete_exam(db, exam, admin)


@router.get("/exams/{exam_id}/assignees", response_model=list[ExamAssigneeOut])
def list_assignees(
    exam_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    exam = get_exam_or_404(db, exam_id)
    ensure_same_org(exam, admin)
    rows = db.scalars(select(ExamAssignee).where(ExamAssignee.exam_id == exam_id).order_by(ExamAssignee.id)).all()
    result = []
    for row in rows:
        username = db.get(User, row.user_id).username if row.user_id else None
        class_name = db.get(ClassRoom, row.class_id).name if row.class_id else None
        result.append(
            {
                "id": row.id,
                "exam_id": row.exam_id,
                "user_id": row.user_id,
                "class_id": row.class_id,
                "username": username,
                "class_name": class_name,
            }
        )
    return result


@router.put("/exams/{exam_id}/assignees", response_model=list[ExamAssigneeOut])
def replace_assignees(
    exam_id: int,
    payload: ExamAssigneeIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    exam = get_exam_or_404(db, exam_id)
    ensure_same_org(exam, admin)
    ensure_draft(exam)

    user_ids = sorted(set(payload.user_ids))
    class_ids = sorted(set(payload.class_ids))
    if user_ids:
        students = db.scalars(
            select(User).where(User.id.in_(user_ids), User.role == "student", User.org_id == admin.org_id)
        ).all()
        if len(students) != len(user_ids):
            raise HTTPException(status_code=422, detail="存在无效或非本组织学生")
    if class_ids:
        rooms = db.scalars(
            select(ClassRoom).where(ClassRoom.id.in_(class_ids), ClassRoom.org_id == admin.org_id)
        ).all()
        if len(rooms) != len(class_ids):
            raise HTTPException(status_code=422, detail="存在无效或非本组织班级")

    set_exam_assignees(
        db,
        exam_id=exam_id,
        org_id=admin.org_id,
        user_ids=user_ids,
        class_ids=class_ids,
    )
    db.commit()
    return list_assignees(exam_id, db, admin)


@router.get("/exams/{exam_id}/participants", response_model=list[ExamParticipantOut])
def list_participants(
    exam_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    exam = get_exam_or_404(db, exam_id)
    ensure_same_org(exam, admin)
    rows = db.scalars(select(ExamParticipant).where(ExamParticipant.exam_id == exam_id).order_by(ExamParticipant.id)).all()
    result = []
    for row in rows:
        user = db.get(User, row.user_id)
        room = db.get(ClassRoom, row.class_id) if row.class_id else None
        result.append(
            {
                "user_id": row.user_id,
                "username": user.username if user else str(row.user_id),
                "class_id": row.class_id,
                "class_name": room.name if room else None,
            }
        )
    return result

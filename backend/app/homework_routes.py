"""Admin + student homework APIs (independent of exams)."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import get_db
from .homework_models import Homework, HomeworkAssignee, HomeworkQuestion, HomeworkSubmission
from .homework_schemas import (
    HomeworkAnswerIn,
    HomeworkAssigneesIn,
    HomeworkCreate,
    HomeworkDetail,
    HomeworkJudgeOut,
    HomeworkOut,
    HomeworkPage,
    HomeworkPatch,
    HomeworkQuestionOut,
    HomeworkQuestionsReplace,
    HomeworkScoreRow,
    StudentHomeworkSummary,
)
from .models import User
from .org_models import ClassMember, ClassRoom
from .question_models import ProgrammingProblem, Question, TestCase
from .security import current_user, require_admin

router = APIRouter(tags=["homeworks"])


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _as_aware(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value


def _snapshot_question(db: Session, question: Question) -> dict:
    problem = db.scalar(
        select(ProgrammingProblem).where(ProgrammingProblem.question_id == question.id)
    )
    programming = None
    if problem:
        cases = db.scalars(
            select(TestCase)
            .where(TestCase.programming_problem_id == problem.id)
            .order_by(TestCase.id)
        ).all()
        programming = {
            "allowed_languages": problem.allowed_languages,
            "time_limit_ms": problem.time_limit_ms,
            "memory_limit_kb": problem.memory_limit_kb,
            "test_cases": [
                {
                    "input_data": case.input_data,
                    "expected_output": case.expected_output,
                    "is_public": case.is_public,
                    "score": case.score,
                }
                for case in cases
            ],
        }
    return {
        "question_code": question.question_code,
        "type": question.type,
        "title": question.title,
        "content": question.content,
        "difficulty": question.difficulty,
        "answer": question.answer,
        "explanation": question.explanation,
        "programming": programming,
        "qa_rubrics": getattr(question, "qa_rubrics", None),
    }


def _get_homework_admin(db: Session, homework_id: int, admin: User) -> Homework:
    row = db.get(Homework, homework_id)
    if row is None or row.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="Homework not found")
    return row


def _class_ids(db: Session, homework_id: int) -> list[int]:
    return list(
        db.scalars(
            select(HomeworkAssignee.class_id).where(
                HomeworkAssignee.homework_id == homework_id
            )
        ).all()
    )


def _class_names(db: Session, class_ids: list[int]) -> list[str]:
    if not class_ids:
        return []
    rows = db.scalars(select(ClassRoom).where(ClassRoom.id.in_(class_ids))).all()
    by_id = {row.id: row.name for row in rows}
    return [by_id[cid] for cid in class_ids if cid in by_id]


def _question_count(db: Session, homework_id: int) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(HomeworkQuestion)
            .where(HomeworkQuestion.homework_id == homework_id)
        )
        or 0
    )


def _to_out(db: Session, row: Homework) -> dict:
    class_ids = _class_ids(db, row.id)
    return {
        "id": row.id,
        "org_id": row.org_id,
        "title": row.title,
        "description": row.description,
        "starts_at": row.starts_at,
        "due_at": row.due_at,
        "allow_late": row.allow_late,
        "max_submissions": row.max_submissions,
        "status": row.status,
        "created_by": row.created_by,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
        "question_count": _question_count(db, row.id),
        "class_ids": class_ids,
        "class_names": _class_names(db, class_ids),
    }


def _question_out(link: HomeworkQuestion, *, student_view: bool = False) -> dict:
    snap = link.question_snapshot or {}
    programming = snap.get("programming")
    if student_view and isinstance(programming, dict):
        cases = programming.get("test_cases") or []
        programming = {
            **programming,
            "test_cases": [c for c in cases if c.get("is_public")],
        }
    return {
        "id": link.id,
        "question_id": link.question_id,
        "position": link.position,
        "score": link.score,
        "question_code": snap.get("question_code"),
        "type": snap.get("type"),
        "title": snap.get("title"),
        "content": snap.get("content"),
        "difficulty": snap.get("difficulty"),
        "programming": programming,
        "options": None,
    }


def _student_class_ids(db: Session, user_id: int) -> set[int]:
    return set(
        db.scalars(select(ClassMember.class_id).where(ClassMember.user_id == user_id)).all()
    )


def _assert_student_assigned(db: Session, homework: Homework, user: User) -> None:
    if homework.status not in ("PUBLISHED", "CLOSED"):
        raise HTTPException(status_code=404, detail="Homework not found")
    assigned = set(_class_ids(db, homework.id))
    if not assigned:
        raise HTTPException(status_code=403, detail="Homework is not assigned to any class")
    mine = _student_class_ids(db, user.id)
    if not mine.intersection(assigned):
        raise HTTPException(status_code=403, detail="Homework is not assigned to your class")


def _within_window(homework: Homework, *, for_submit: bool) -> None:
    now = _now()
    starts = _as_aware(homework.starts_at)
    due = _as_aware(homework.due_at)
    if starts and now < starts:
        raise HTTPException(status_code=409, detail="Homework has not started yet")
    if homework.status == "CLOSED":
        raise HTTPException(status_code=409, detail="Homework is closed")
    if for_submit and due and now > due and not homework.allow_late:
        raise HTTPException(status_code=422, detail="Homework deadline has passed")


def _grade_objective(question_type: str, expected: Any, submitted: Any) -> bool | None:
    if question_type in ("SINGLE_CHOICE", "TRUE_FALSE"):
        return submitted == expected
    if question_type == "MULTIPLE_CHOICE":
        if not isinstance(submitted, list) or not isinstance(expected, list):
            return False
        return sorted(submitted) == sorted(expected)
    if question_type == "FILL_BLANK":
        if isinstance(expected, list):
            if not isinstance(submitted, list) or len(submitted) != len(expected):
                return False
            return all(
                str(a).strip() == str(b).strip() for a, b in zip(submitted, expected)
            )
        return str(submitted).strip() == str(expected).strip()
    return None


# ---------------------------------------------------------------------------
# Admin
# ---------------------------------------------------------------------------


@router.get("/admin/homeworks", response_model=HomeworkPage)
def admin_list_homeworks(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    stmt = select(Homework).where(Homework.org_id == admin.org_id)
    if status:
        stmt = stmt.where(Homework.status == status)
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = db.scalars(
        stmt.order_by(Homework.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()
    return {
        "items": [_to_out(db, row) for row in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
    }


@router.post("/admin/homeworks", response_model=HomeworkOut, status_code=201)
def admin_create_homework(
    payload: HomeworkCreate,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    row = Homework(
        org_id=admin.org_id,
        title=payload.title.strip(),
        description=payload.description,
        starts_at=payload.starts_at,
        due_at=payload.due_at,
        allow_late=payload.allow_late,
        max_submissions=payload.max_submissions,
        status="DRAFT",
        created_by=admin.id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return _to_out(db, row)


@router.get("/admin/homeworks/{homework_id}", response_model=HomeworkDetail)
def admin_get_homework(
    homework_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    row = _get_homework_admin(db, homework_id, admin)
    links = db.scalars(
        select(HomeworkQuestion)
        .where(HomeworkQuestion.homework_id == row.id)
        .order_by(HomeworkQuestion.position)
    ).all()
    out = _to_out(db, row)
    out["questions"] = [_question_out(link) for link in links]
    return out


@router.patch("/admin/homeworks/{homework_id}", response_model=HomeworkOut)
def admin_patch_homework(
    homework_id: int,
    payload: HomeworkPatch,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    row = _get_homework_admin(db, homework_id, admin)
    if row.status != "DRAFT":
        # Allow due/late/max tweaks after publish; block title wipe via closed only.
        allowed = {"due_at", "allow_late", "max_submissions", "description"}
        if set(payload.model_fields_set) - allowed:
            raise HTTPException(
                status_code=409,
                detail="Only due_at/allow_late/max_submissions/description can change after publish",
            )
    changes = payload.model_dump(exclude_unset=True)
    if "title" in changes and changes["title"] is not None:
        changes["title"] = changes["title"].strip()
    for key, value in changes.items():
        setattr(row, key, value)
    row.updated_at = _now()
    db.commit()
    db.refresh(row)
    return _to_out(db, row)


@router.put("/admin/homeworks/{homework_id}/questions", response_model=HomeworkDetail)
def admin_replace_questions(
    homework_id: int,
    payload: HomeworkQuestionsReplace,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    row = _get_homework_admin(db, homework_id, admin)
    if row.status != "DRAFT":
        raise HTTPException(status_code=409, detail="Questions locked after publish")
    qids = [item.question_id for item in payload.items]
    found = {
        q.id: q
        for q in db.scalars(
            select(Question).where(Question.id.in_(qids), Question.deleted_at.is_(None))
        ).all()
    } if qids else {}
    missing = [qid for qid in qids if qid not in found]
    if missing:
        raise HTTPException(status_code=400, detail=f"Questions not found: {missing[:5]}")

    existing = db.scalars(
        select(HomeworkQuestion).where(HomeworkQuestion.homework_id == row.id)
    ).all()
    for link in existing:
        db.delete(link)
    db.flush()
    for item in payload.items:
        db.add(
            HomeworkQuestion(
                homework_id=row.id,
                question_id=item.question_id,
                position=item.position,
                score=item.score,
                question_snapshot=None,
            )
        )
    row.updated_at = _now()
    db.commit()
    return admin_get_homework(homework_id, db, admin)


@router.put("/admin/homeworks/{homework_id}/assignees", response_model=HomeworkOut)
def admin_replace_assignees(
    homework_id: int,
    payload: HomeworkAssigneesIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    row = _get_homework_admin(db, homework_id, admin)
    class_ids = list(dict.fromkeys(payload.class_ids))
    if class_ids:
        found = set(
            db.scalars(
                select(ClassRoom.id).where(
                    ClassRoom.id.in_(class_ids), ClassRoom.org_id == admin.org_id
                )
            ).all()
        )
        missing = [cid for cid in class_ids if cid not in found]
        if missing:
            raise HTTPException(status_code=400, detail=f"Classes not found: {missing[:5]}")
    existing = db.scalars(
        select(HomeworkAssignee).where(HomeworkAssignee.homework_id == row.id)
    ).all()
    for a in existing:
        db.delete(a)
    db.flush()
    for cid in class_ids:
        db.add(HomeworkAssignee(homework_id=row.id, class_id=cid))
    row.updated_at = _now()
    db.commit()
    db.refresh(row)
    return _to_out(db, row)


@router.post("/admin/homeworks/{homework_id}/publish", response_model=HomeworkOut)
def admin_publish_homework(
    homework_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    row = _get_homework_admin(db, homework_id, admin)
    if row.status != "DRAFT":
        raise HTTPException(status_code=409, detail="Only draft homeworks can be published")
    links = db.scalars(
        select(HomeworkQuestion).where(HomeworkQuestion.homework_id == row.id)
    ).all()
    if not links:
        raise HTTPException(status_code=400, detail="Cannot publish homework without questions")
    if not _class_ids(db, row.id):
        raise HTTPException(status_code=400, detail="Assign at least one class before publish")
    for link in links:
        question = db.get(Question, link.question_id)
        if question is None or question.deleted_at is not None:
            raise HTTPException(status_code=400, detail=f"Question {link.question_id} missing")
        link.question_snapshot = _snapshot_question(db, question)
    row.status = "PUBLISHED"
    row.updated_at = _now()
    db.commit()
    db.refresh(row)
    return _to_out(db, row)


@router.post("/admin/homeworks/{homework_id}/close", response_model=HomeworkOut)
def admin_close_homework(
    homework_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    row = _get_homework_admin(db, homework_id, admin)
    if row.status != "PUBLISHED":
        raise HTTPException(status_code=409, detail="Only published homeworks can be closed")
    row.status = "CLOSED"
    row.updated_at = _now()
    db.commit()
    db.refresh(row)
    return _to_out(db, row)


@router.get("/admin/homeworks/{homework_id}/scores", response_model=list[HomeworkScoreRow])
def admin_homework_scores(
    homework_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    row = _get_homework_admin(db, homework_id, admin)
    links = {
        link.id: link
        for link in db.scalars(
            select(HomeworkQuestion).where(HomeworkQuestion.homework_id == row.id)
        ).all()
    }
    subs = db.scalars(
        select(HomeworkSubmission)
        .where(
            HomeworkSubmission.homework_id == row.id,
            HomeworkSubmission.kind == "SUBMIT",
        )
        .order_by(HomeworkSubmission.id.desc())
    ).all()
    # Latest SUBMIT per (user, question)
    latest: dict[tuple[int, int], HomeworkSubmission] = {}
    for sub in subs:
        key = (sub.user_id, sub.homework_question_id)
        if key not in latest:
            latest[key] = sub
    user_ids = {uid for uid, _ in latest}
    users = {
        u.id: u.username
        for u in db.scalars(select(User).where(User.id.in_(user_ids))).all()
    } if user_ids else {}
    result = []
    for (uid, hqid), sub in sorted(latest.items(), key=lambda x: (x[0][0], x[0][1])):
        link = links.get(hqid)
        snap = (link.question_snapshot or {}) if link else {}
        result.append(
            {
                "user_id": uid,
                "username": users.get(uid),
                "homework_question_id": hqid,
                "question_title": snap.get("title"),
                "attempt_no": sub.attempt_no,
                "is_correct": sub.is_correct,
                "earned_score": sub.earned_score,
                "created_at": sub.created_at,
            }
        )
    return result


@router.get("/admin/homeworks/{homework_id}/scores.csv")
def admin_homework_scores_csv(
    homework_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    rows = admin_homework_scores(homework_id, db, admin)
    lines = ["user_id,username,homework_question_id,question_title,attempt_no,is_correct,earned_score,created_at"]
    for row in rows:
        title = (row["question_title"] or "").replace('"', "'")
        lines.append(
            f'{row["user_id"]},"{row["username"] or ""}",{row["homework_question_id"]},'
            f'"{title}",{row["attempt_no"]},{row["is_correct"]},{row["earned_score"]},'
            f'{row["created_at"]}'
        )
    body = "\n".join(lines) + "\n"
    return Response(
        content=body,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="homework-{homework_id}-scores.csv"'},
    )


# ---------------------------------------------------------------------------
# Student
# ---------------------------------------------------------------------------


@router.get("/student/homeworks", response_model=list[StudentHomeworkSummary])
def student_list_homeworks(
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    if user.role != "student":
        raise HTTPException(status_code=403, detail="Students only")
    mine = _student_class_ids(db, user.id)
    if not mine:
        return []
    hw_ids = set(
        db.scalars(
            select(HomeworkAssignee.homework_id).where(
                HomeworkAssignee.class_id.in_(mine)
            )
        ).all()
    )
    if not hw_ids:
        return []
    rows = db.scalars(
        select(Homework)
        .where(
            Homework.id.in_(hw_ids),
            Homework.org_id == user.org_id,
            Homework.status.in_(("PUBLISHED", "CLOSED")),
        )
        .order_by(Homework.id.desc())
    ).all()
    result = []
    for row in rows:
        links = db.scalars(
            select(HomeworkQuestion).where(HomeworkQuestion.homework_id == row.id)
        ).all()
        max_total = sum(link.score for link in links)
        # Latest SUBMIT score per question
        earned = 0
        submitted = 0
        for link in links:
            latest = db.scalar(
                select(HomeworkSubmission)
                .where(
                    HomeworkSubmission.homework_id == row.id,
                    HomeworkSubmission.user_id == user.id,
                    HomeworkSubmission.homework_question_id == link.id,
                    HomeworkSubmission.kind == "SUBMIT",
                )
                .order_by(HomeworkSubmission.id.desc())
                .limit(1)
            )
            if latest is not None:
                submitted += 1
                if latest.earned_score is not None:
                    earned += latest.earned_score
        result.append(
            {
                "id": row.id,
                "title": row.title,
                "description": row.description,
                "starts_at": row.starts_at,
                "due_at": row.due_at,
                "allow_late": row.allow_late,
                "max_submissions": row.max_submissions,
                "status": row.status,
                "question_count": len(links),
                "submitted_count": submitted,
                "earned_total": earned if submitted else None,
                "max_total": max_total,
            }
        )
    return result


@router.get("/student/homeworks/{homework_id}", response_model=HomeworkDetail)
def student_get_homework(
    homework_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    if user.role != "student":
        raise HTTPException(status_code=403, detail="Students only")
    row = db.get(Homework, homework_id)
    if row is None or row.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Homework not found")
    _assert_student_assigned(db, row, user)
    links = db.scalars(
        select(HomeworkQuestion)
        .where(HomeworkQuestion.homework_id == row.id)
        .order_by(HomeworkQuestion.position)
    ).all()
    out = _to_out(db, row)
    out["questions"] = [_question_out(link, student_view=True) for link in links]
    return out


def _submit_count(db: Session, *, user_id: int, homework_question_id: int) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(HomeworkSubmission)
            .where(
                HomeworkSubmission.user_id == user_id,
                HomeworkSubmission.homework_question_id == homework_question_id,
                HomeworkSubmission.kind == "SUBMIT",
            )
        )
        or 0
    )


@router.post(
    "/student/homeworks/{homework_id}/questions/{homework_question_id}/run",
    response_model=HomeworkJudgeOut,
)
def student_run_homework(
    homework_id: int,
    homework_question_id: int,
    payload: HomeworkAnswerIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    if user.role != "student":
        raise HTTPException(status_code=403, detail="Students only")
    from .judge0_limiter import check_user_judge_rate
    from .programming_judge import judge_exam_programming_public_only, public_judge_detail

    row = db.get(Homework, homework_id)
    if row is None or row.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Homework not found")
    _assert_student_assigned(db, row, user)
    _within_window(row, for_submit=False)
    link = db.get(HomeworkQuestion, homework_question_id)
    if link is None or link.homework_id != row.id:
        raise HTTPException(status_code=404, detail="Question not found")
    snap = link.question_snapshot or {}
    if snap.get("type") != "PROGRAMMING":
        raise HTTPException(status_code=422, detail="Only programming questions support run")
    check_user_judge_rate(user.id)
    is_correct, detail = judge_exam_programming_public_only(
        submitted=payload.answer,
        programming_snapshot=snap.get("programming"),
    )
    db.add(
        HomeworkSubmission(
            homework_id=row.id,
            user_id=user.id,
            homework_question_id=link.id,
            attempt_no=1,
            answer=payload.answer,
            kind="RUN",
            is_correct=is_correct,
            earned_score=None,
            judge_detail=detail,
        )
    )
    db.commit()
    return {
        "homework_question_id": link.id,
        "kind": "RUN",
        "is_correct": is_correct,
        "earned_score": None,
        "attempt_no": None,
        "submissions_used": _submit_count(db, user_id=user.id, homework_question_id=link.id),
        "max_submissions": row.max_submissions,
        "judge_detail": public_judge_detail(detail),
    }


@router.post(
    "/student/homeworks/{homework_id}/questions/{homework_question_id}/submit",
    response_model=HomeworkJudgeOut,
)
def student_submit_homework(
    homework_id: int,
    homework_question_id: int,
    payload: HomeworkAnswerIn,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    if user.role != "student":
        raise HTTPException(status_code=403, detail="Students only")
    from .judge0_limiter import check_user_judge_rate
    from .programming_judge import judge_exam_programming, public_judge_detail

    row = db.get(Homework, homework_id)
    if row is None or row.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Homework not found")
    _assert_student_assigned(db, row, user)
    _within_window(row, for_submit=True)
    link = db.get(HomeworkQuestion, homework_question_id)
    if link is None or link.homework_id != row.id:
        raise HTTPException(status_code=404, detail="Question not found")

    used = _submit_count(db, user_id=user.id, homework_question_id=link.id)
    if row.max_submissions > 0 and used >= row.max_submissions:
        raise HTTPException(
            status_code=422,
            detail=f"Submission limit reached ({row.max_submissions})",
        )

    snap = link.question_snapshot or {}
    qtype = snap.get("type")
    earned: int | None = None
    is_correct: bool | None = None
    detail: dict | None = None

    if qtype == "PROGRAMMING":
        check_user_judge_rate(user.id)
        earned, is_correct, detail = judge_exam_programming(
            submitted=payload.answer,
            programming_snapshot=snap.get("programming"),
            paper_score=link.score,
        )
    elif qtype == "SHORT_ANSWER":
        is_correct = None
        earned = None
        detail = {"status": "SKIPPED", "message": "简答题待人工批改"}
    else:
        ok = _grade_objective(qtype or "", snap.get("answer"), payload.answer)
        is_correct = ok
        earned = link.score if ok else 0
        detail = None

    attempt_no = used + 1
    db.add(
        HomeworkSubmission(
            homework_id=row.id,
            user_id=user.id,
            homework_question_id=link.id,
            attempt_no=attempt_no,
            answer=payload.answer,
            kind="SUBMIT",
            is_correct=is_correct,
            earned_score=earned,
            judge_detail=detail,
        )
    )
    db.commit()
    return {
        "homework_question_id": link.id,
        "kind": "SUBMIT",
        "is_correct": is_correct,
        "earned_score": earned,
        "attempt_no": attempt_no,
        "submissions_used": attempt_no,
        "max_submissions": row.max_submissions,
        "judge_detail": public_judge_detail(detail) if detail else None,
    }


@router.get(
    "/student/homeworks/{homework_id}/questions/{homework_question_id}/submissions",
)
def student_list_submissions(
    homework_id: int,
    homework_question_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    if user.role != "student":
        raise HTTPException(status_code=403, detail="Students only")
    from .programming_judge import public_judge_detail

    row = db.get(Homework, homework_id)
    if row is None or row.org_id != user.org_id:
        raise HTTPException(status_code=404, detail="Homework not found")
    _assert_student_assigned(db, row, user)
    link = db.get(HomeworkQuestion, homework_question_id)
    if link is None or link.homework_id != row.id:
        raise HTTPException(status_code=404, detail="Question not found")
    rows = db.scalars(
        select(HomeworkSubmission)
        .where(
            HomeworkSubmission.user_id == user.id,
            HomeworkSubmission.homework_question_id == link.id,
        )
        .order_by(HomeworkSubmission.id.desc())
        .limit(50)
    ).all()
    return [
        {
            "id": r.id,
            "kind": r.kind,
            "attempt_no": r.attempt_no,
            "is_correct": r.is_correct,
            "earned_score": r.earned_score,
            "judge_detail": public_judge_detail(r.judge_detail),
            "created_at": r.created_at,
        }
        for r in rows
    ]

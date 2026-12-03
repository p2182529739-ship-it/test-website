"""Admin analytics: exam summary and knowledge-tag accuracy (read-only)."""

from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .attempt_models import AttemptAnswer, ExamAttempt
from .db import get_db
from .exam_models import Exam, ExamParticipant, ExamQuestion, ExamQuestionSnapshot
from .grade_models import StudentExamGrade
from .grade_reconcile import exam_window_closed, maybe_reconcile_exam
from .models import User
from .org_models import ClassMember, ClassRoom, Student
from .question_models import Question, QuestionTag, Tag
from .security import require_admin

router = APIRouter(tags=["analytics"])

PASS_SCORE_RATIO = 0.6


def _org_exam_or_404(db: Session, exam_id: int, admin: User) -> Exam:
    exam = db.get(Exam, exam_id)
    if exam is None or exam.deleted_at is not None or exam.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="Exam not found")
    return exam


@router.get("/admin/analytics/summary")
def analytics_summary(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Org-level exam list with participation and score aggregates."""
    exams = db.scalars(
        select(Exam)
        .where(
            Exam.org_id == admin.org_id,
            Exam.deleted_at.is_(None),
            Exam.status == "PUBLISHED",
        )
        .order_by(Exam.id.desc())
        .limit(50)
    ).all()
    items = []
    for exam in exams:
        participant_count = (
            db.scalar(
                select(func.count())
                .select_from(ExamParticipant)
                .where(ExamParticipant.exam_id == exam.id)
            )
            or 0
        )
        submitted = db.scalars(
            select(ExamAttempt).where(
                ExamAttempt.exam_id == exam.id,
                ExamAttempt.status.in_(("SUBMITTED", "TIMED_OUT")),
            )
        ).all()
        submitted_count = len(submitted)
        scores = [row.total_score for row in submitted if row.total_score is not None]
        avg_score = round(sum(scores) / len(scores), 1) if scores else None
        max_scores = [row.max_score for row in submitted if row.max_score]
        passed = 0
        for row in submitted:
            if row.total_score is None:
                continue
            threshold = (row.max_score or 0) * PASS_SCORE_RATIO if row.max_score else 60
            if row.total_score >= threshold:
                passed += 1
        pass_rate = round(passed / submitted_count * 100, 1) if submitted_count else None
        items.append(
            {
                "exam_id": exam.id,
                "title": exam.title,
                "participant_count": participant_count,
                "submitted_count": submitted_count,
                "average_score": avg_score,
                "pass_rate": pass_rate,
                "scores_published": bool(getattr(exam, "scores_published", False)),
                "max_score_sample": max(max_scores) if max_scores else None,
            }
        )
    return {"items": items, "pass_threshold_ratio": PASS_SCORE_RATIO}


@router.get("/admin/analytics/exams/{exam_id}/knowledge")
def exam_knowledge_accuracy(
    exam_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Per knowledge-tag accuracy for submitted answers on one exam."""
    exam = _org_exam_or_404(db, exam_id, admin)
    links = db.scalars(
        select(ExamQuestion)
        .where(ExamQuestion.exam_id == exam.id)
        .order_by(ExamQuestion.position)
    ).all()
    if not links:
        return {"exam_id": exam.id, "title": exam.title, "tags": []}

    link_ids = [link.id for link in links]
    question_ids = [link.question_id for link in links]

    tag_rows = db.execute(
        select(QuestionTag.question_id, Tag.id, Tag.name, Tag.full_path)
        .join(Tag, Tag.id == QuestionTag.tag_id)
        .where(QuestionTag.question_id.in_(question_ids))
    ).all()
    tags_by_question: dict[int, list[tuple[int, str, str | None]]] = {}
    for qid, tid, name, full_path in tag_rows:
        tags_by_question.setdefault(qid, []).append((tid, name, full_path))

    answers = db.execute(
        select(AttemptAnswer.exam_question_id, AttemptAnswer.is_correct)
        .join(ExamAttempt, ExamAttempt.id == AttemptAnswer.attempt_id)
        .where(
            ExamAttempt.exam_id == exam.id,
            ExamAttempt.status.in_(("SUBMITTED", "TIMED_OUT")),
            AttemptAnswer.exam_question_id.in_(link_ids),
        )
    ).all()

    qid_by_link = {link.id: link.question_id for link in links}
    stats: dict[str, dict] = {}
    for exam_question_id, is_correct in answers:
        qid = qid_by_link.get(exam_question_id)
        if qid is None:
            continue
        tags = tags_by_question.get(qid) or [(0, "未标注", None)]
        for tid, name, full_path in tags:
            key = str(tid)
            bucket = stats.setdefault(
                key,
                {
                    "tag_id": tid or None,
                    "name": name,
                    "full_path": full_path or name,
                    "answered": 0,
                    "correct": 0,
                },
            )
            bucket["answered"] += 1
            if is_correct is True:
                bucket["correct"] += 1

    result = []
    for bucket in stats.values():
        answered = bucket["answered"]
        result.append(
            {
                **bucket,
                "accuracy": round(bucket["correct"] / answered * 100, 1) if answered else None,
            }
        )
    result.sort(key=lambda row: (row["accuracy"] is None, row["accuracy"] or 0, row["name"]))
    return {"exam_id": exam.id, "title": exam.title, "tags": result}


@router.get("/admin/analytics/exams/{exam_id}/classes")
def exam_class_averages(
    exam_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Average scores by student class for one exam (plus submit / absent rates)."""
    exam = _org_exam_or_404(db, exam_id, admin)
    if exam_window_closed(exam):
        maybe_reconcile_exam(db, exam.id)
        db.commit()

    participants = db.scalars(
        select(ExamParticipant).where(ExamParticipant.exam_id == exam.id)
    ).all()
    roster_by_class: dict[int | None, set[int]] = {}
    for part in participants:
        roster_by_class.setdefault(part.class_id, set()).add(part.user_id)

    grades = db.scalars(
        select(StudentExamGrade).where(
            StudentExamGrade.org_id == admin.org_id,
            StudentExamGrade.exam_id == exam.id,
        )
    ).all()
    submitted_by_class: dict[int | None, list[int]] = {}
    absent_by_class: dict[int | None, int] = {}
    for grade in grades:
        cid = grade.class_id
        if grade.scoring_status == "ABSENT" or grade.attempt_status == "ABSENT":
            absent_by_class[cid] = absent_by_class.get(cid, 0) + 1
        elif grade.total_score is not None:
            submitted_by_class.setdefault(cid, []).append(int(grade.total_score))

    # Fallback: attempts when grades projection empty.
    if not grades:
        attempt_rows = db.execute(
            select(
                ClassMember.class_id,
                ExamAttempt.user_id,
                ExamAttempt.total_score,
            )
            .select_from(ExamAttempt)
            .join(ClassMember, ClassMember.user_id == ExamAttempt.user_id)
            .where(
                ExamAttempt.exam_id == exam.id,
                ExamAttempt.status.in_(("SUBMITTED", "TIMED_OUT")),
            )
        ).all()
        for cid, _uid, score in attempt_rows:
            if score is not None:
                submitted_by_class.setdefault(cid, []).append(int(score))

    class_ids = set(roster_by_class) | set(submitted_by_class) | set(absent_by_class)
    class_ids.discard(None)
    rooms = {
        c.id: c
        for c in db.scalars(
            select(ClassRoom).where(ClassRoom.id.in_(class_ids or {-1}))
        ).all()
    }
    classes_out = []
    for cid in sorted(class_ids, key=lambda i: (rooms[i].name if i in rooms else "")):
        room = rooms.get(cid)  # type: ignore[arg-type]
        roster = len(roster_by_class.get(cid, set()))
        scores = submitted_by_class.get(cid, [])
        submitted_count = len(scores)
        absent_count = absent_by_class.get(cid, 0)
        if roster == 0 and participants:
            # Prefer participant roster; if class only from grades, estimate.
            roster = submitted_count + absent_count
        submit_rate = (
            round(submitted_count / roster * 100, 1) if roster else None
        )
        classes_out.append(
            {
                "class_id": cid,
                "class_name": room.name if room else f"班级#{cid}",
                "participant_count": roster,
                "submitted_count": submitted_count,
                "absent_count": absent_count,
                "submit_rate": submit_rate,
                "average_score": (
                    round(sum(scores) / len(scores), 1) if scores else None
                ),
            }
        )
    # Unassigned class bucket
    if None in roster_by_class or None in submitted_by_class or None in absent_by_class:
        scores = submitted_by_class.get(None, [])
        roster = len(roster_by_class.get(None, set()))
        submitted_count = len(scores)
        absent_count = absent_by_class.get(None, 0)
        if roster == 0:
            roster = submitted_count + absent_count
        classes_out.append(
            {
                "class_id": None,
                "class_name": "未分班",
                "participant_count": roster,
                "submitted_count": submitted_count,
                "absent_count": absent_count,
                "submit_rate": (
                    round(submitted_count / roster * 100, 1) if roster else None
                ),
                "average_score": (
                    round(sum(scores) / len(scores), 1) if scores else None
                ),
            }
        )
    return {"exam_id": exam.id, "title": exam.title, "classes": classes_out}


@router.get("/admin/analytics/exams/{exam_id}/score-bands")
def exam_score_bands(
    exam_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Score distribution bands; ABSENT counted separately as 未考试."""
    exam = _org_exam_or_404(db, exam_id, admin)
    if exam_window_closed(exam):
        maybe_reconcile_exam(db, exam.id)
        db.commit()

    grades = db.scalars(
        select(StudentExamGrade).where(
            StudentExamGrade.org_id == admin.org_id,
            StudentExamGrade.exam_id == exam.id,
        )
    ).all()
    absent_count = 0
    scored: list[tuple[int, int]] = []
    if grades:
        for grade in grades:
            if grade.scoring_status == "ABSENT" or grade.attempt_status == "ABSENT":
                absent_count += 1
            elif grade.total_score is not None:
                scored.append((int(grade.total_score), int(grade.max_score or 0)))
    else:
        attempts = db.scalars(
            select(ExamAttempt).where(
                ExamAttempt.exam_id == exam.id,
                ExamAttempt.status.in_(("SUBMITTED", "TIMED_OUT")),
            )
        ).all()
        for row in attempts:
            if row.total_score is not None:
                scored.append((int(row.total_score), int(row.max_score or 0)))

    max_score = max((m for _s, m in scored), default=100) or 100
    # Fixed percentage-style bands relative to paper max.
    band_defs = [
        ("0–59%", 0.0, 0.6),
        ("60–69%", 0.6, 0.7),
        ("70–79%", 0.7, 0.8),
        ("80–89%", 0.8, 0.9),
        ("90–100%", 0.9, 1.0001),
    ]
    bands = []
    for label, lo, hi in band_defs:
        count = 0
        for score, paper_max in scored:
            ratio = score / paper_max if paper_max else 0
            if lo <= ratio < hi:
                count += 1
        bands.append({"label": label, "count": count})
    return {
        "exam_id": exam.id,
        "title": exam.title,
        "max_score": max_score,
        "scored_count": len(scored),
        "absent_count": absent_count,
        "bands": bands,
    }


@router.get("/admin/analytics/exams/{exam_id}/wrong-questions")
def exam_wrong_questions(
    exam_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Questions with highest wrong rate among submitted attempts."""
    exam = _org_exam_or_404(db, exam_id, admin)
    links = db.scalars(
        select(ExamQuestion)
        .where(ExamQuestion.exam_id == exam.id)
        .order_by(ExamQuestion.position)
    ).all()
    if not links:
        return {"exam_id": exam.id, "title": exam.title, "items": []}

    link_ids = [link.id for link in links]
    snaps = {
        s.exam_question_id: s
        for s in db.scalars(
            select(ExamQuestionSnapshot).where(
                ExamQuestionSnapshot.exam_question_id.in_(link_ids)
            )
        ).all()
    }
    questions = {
        q.id: q
        for q in db.scalars(
            select(Question).where(Question.id.in_({link.question_id for link in links}))
        ).all()
    }
    answers = db.execute(
        select(
            AttemptAnswer.exam_question_id,
            AttemptAnswer.is_correct,
        )
        .join(ExamAttempt, ExamAttempt.id == AttemptAnswer.attempt_id)
        .where(
            ExamAttempt.exam_id == exam.id,
            ExamAttempt.status.in_(("SUBMITTED", "TIMED_OUT")),
            AttemptAnswer.exam_question_id.in_(link_ids),
        )
    ).all()
    stats: dict[int, dict] = {
        link.id: {"answered": 0, "wrong": 0, "correct": 0} for link in links
    }
    for eq_id, is_correct in answers:
        bucket = stats.get(eq_id)
        if bucket is None:
            continue
        bucket["answered"] += 1
        if is_correct is True:
            bucket["correct"] += 1
        else:
            bucket["wrong"] += 1

    items = []
    for link in links:
        bucket = stats[link.id]
        answered = bucket["answered"]
        if answered == 0:
            continue
        snap = snaps.get(link.id)
        q = questions.get(link.question_id)
        title = snap.title if snap else (q.title if q else f"Q{link.position}")
        qtype = snap.type if snap else (q.type if q else "")
        wrong_rate = round(bucket["wrong"] / answered * 100, 1)
        items.append(
            {
                "exam_question_id": link.id,
                "position": link.position,
                "title": title,
                "type": qtype,
                "answered": answered,
                "wrong": bucket["wrong"],
                "correct": bucket["correct"],
                "wrong_rate": wrong_rate,
            }
        )
    items.sort(key=lambda row: (-row["wrong_rate"], row["position"]))
    return {
        "exam_id": exam.id,
        "title": exam.title,
        "items": items[:limit],
    }


def _absent_rows(db: Session, exam: Exam, admin: User) -> list[dict]:
    if exam_window_closed(exam):
        maybe_reconcile_exam(db, exam.id)
        db.commit()

    grades = db.scalars(
        select(StudentExamGrade).where(
            StudentExamGrade.org_id == admin.org_id,
            StudentExamGrade.exam_id == exam.id,
            StudentExamGrade.scoring_status == "ABSENT",
        )
    ).all()
    if grades:
        return [
            {
                "user_id": g.user_id,
                "student_no": g.student_no,
                "student_name": g.student_name,
                "class_id": g.class_id,
                "class_name": g.class_name,
                "remark": g.remark or "未考试",
            }
            for g in grades
        ]

    # Open exam / no projection: participants without an attempt.
    participants = db.scalars(
        select(ExamParticipant).where(ExamParticipant.exam_id == exam.id)
    ).all()
    if not participants:
        return []
    attempted = set(
        db.scalars(
            select(ExamAttempt.user_id).where(ExamAttempt.exam_id == exam.id)
        ).all()
    )
    missing = [p for p in participants if p.user_id not in attempted]
    user_ids = [p.user_id for p in missing]
    students = {
        s.user_id: s
        for s in db.scalars(select(Student).where(Student.user_id.in_(user_ids or {-1}))).all()
    }
    class_ids = {p.class_id for p in missing if p.class_id} | {
        s.class_id for s in students.values() if s.class_id
    }
    rooms = {
        c.id: c
        for c in db.scalars(select(ClassRoom).where(ClassRoom.id.in_(class_ids or {-1}))).all()
    }
    rows = []
    for part in missing:
        student = students.get(part.user_id)
        cid = part.class_id or (student.class_id if student else None)
        room = rooms.get(cid) if cid else None
        rows.append(
            {
                "user_id": part.user_id,
                "student_no": (student.student_no if student else str(part.user_id)),
                "student_name": (student.real_name if student else str(part.user_id)),
                "class_id": cid,
                "class_name": room.name if room else None,
                "remark": "未考试",
            }
        )
    rows.sort(key=lambda r: (r.get("class_name") or "", r.get("student_no") or ""))
    return rows


@router.get("/admin/analytics/exams/{exam_id}/absent")
def exam_absent_roster(
    exam_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    exam = _org_exam_or_404(db, exam_id, admin)
    rows = _absent_rows(db, exam, admin)
    return {
        "exam_id": exam.id,
        "title": exam.title,
        "total": len(rows),
        "items": rows,
    }


@router.get("/admin/analytics/exams/{exam_id}/absent.csv")
def exam_absent_roster_csv(
    exam_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    exam = _org_exam_or_404(db, exam_id, admin)
    rows = _absent_rows(db, exam, admin)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["学号", "姓名", "班级", "备注"])
    for row in rows:
        writer.writerow(
            [
                row["student_no"],
                row["student_name"],
                row.get("class_name") or "",
                row.get("remark") or "未考试",
            ]
        )
    payload = buf.getvalue().encode("utf-8-sig")
    filename = f"exam_{exam.id}_absent.csv"
    return StreamingResponse(
        io.BytesIO(payload),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )

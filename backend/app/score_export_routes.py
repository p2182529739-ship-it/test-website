"""Exam score export (CSV / Excel) with job audit records."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from openpyxl import Workbook
from sqlalchemy import select
from sqlalchemy.orm import Session

from .attempt_models import AttemptAnswer, ExamAttempt
from .attempt_routes import load_exam_content
from .db import get_db
from .exam_models import Exam, ExamParticipant, ScoreExportJob
from .models import User
from .org_models import ClassMember, ClassRoom, Student
from .security import require_admin
from .storage import export_dir, new_storage_key

router = APIRouter(tags=["score-export"])


def class_name_for_user(db: Session, exam: Exam, user_id: int) -> str:
    participant = db.scalar(
        select(ExamParticipant).where(
            ExamParticipant.exam_id == exam.id,
            ExamParticipant.user_id == user_id,
        )
    )
    if participant and participant.class_id:
        room = db.get(ClassRoom, participant.class_id)
        if room:
            return room.name
    membership = db.scalar(
        select(ClassMember).where(ClassMember.user_id == user_id).limit(1)
    )
    if membership:
        room = db.get(ClassRoom, membership.class_id)
        if room and room.org_id == exam.org_id:
            return room.name
    return ""


def grading_status_for_attempt(db: Session, attempt: ExamAttempt, exam_id: int) -> str:
    if attempt.status == "IN_PROGRESS":
        return "未阅卷"
    rows, snapshots = load_exam_content(db, exam_id)
    manual_ids = []
    for link, question in rows:
        snapshot = snapshots.get(link.id)
        qtype = snapshot.type if snapshot else question.type
        if qtype in ("SHORT_ANSWER", "PROGRAMMING"):
            manual_ids.append(link.id)
    if not manual_ids:
        return "已完成"
    answers = {
        item.exam_question_id: item
        for item in db.scalars(
            select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt.id)
        ).all()
    }
    pending = False
    for link_id in manual_ids:
        item = answers.get(link_id)
        if item is None or item.graded_at is None or item.earned_score is None:
            pending = True
            break
    return "待阅卷" if pending else "已完成"


def build_score_rows(db: Session, exam: Exam, class_id: int | None) -> list[dict]:
    attempts = db.scalars(
        select(ExamAttempt).where(ExamAttempt.exam_id == exam.id).order_by(ExamAttempt.id)
    ).all()
    user_ids = {a.user_id for a in attempts} or {-1}
    users = {
        user.id: user
        for user in db.scalars(select(User).where(User.id.in_(user_ids))).all()
    }
    students = {
        student.user_id: student
        for student in db.scalars(select(Student).where(Student.user_id.in_(user_ids))).all()
    }
    rows = []
    for attempt in attempts:
        if class_id is not None:
            participant = db.scalar(
                select(ExamParticipant).where(
                    ExamParticipant.exam_id == exam.id,
                    ExamParticipant.user_id == attempt.user_id,
                    ExamParticipant.class_id == class_id,
                )
            )
            if participant is None:
                continue
        student = students.get(attempt.user_id)
        user = users.get(attempt.user_id)
        real_name = (student.real_name if student and student.real_name else None) or ""
        graded = sum(
            1
            for item in db.scalars(
                select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt.id)
            ).all()
            if item.is_correct is True
        )
        answered = sum(
            1
            for item in db.scalars(
                select(AttemptAnswer).where(AttemptAnswer.attempt_id == attempt.id)
            ).all()
            if item.answer is not None
        )
        accuracy = (
            round(graded / answered, 4) if answered else None
        )
        status_label = {
            "IN_PROGRESS": "进行中",
            "SUBMITTED": "已交卷",
            "TIMED_OUT": "超时交卷",
        }.get(attempt.status, attempt.status)
        grading = grading_status_for_attempt(db, attempt, exam.id)
        rows.append(
            {
                "身份证号": (student.id_card if student and student.id_card else "") or "",
                "班级": class_name_for_user(db, exam, attempt.user_id),
                "手机号": (student.phone if student and student.phone else "")
                or (user.username if user else ""),
                "姓名": real_name,
                "考试名称": exam.title,
                "考试总分": attempt.max_score,
                "实际得分": attempt.total_score
                if attempt.total_score is not None
                else "",
                "正确率": "" if accuracy is None else f"{accuracy * 100:.1f}%",
                "开始时间": attempt.started_at.isoformat() if attempt.started_at else "",
                "提交时间": attempt.submitted_at.isoformat() if attempt.submitted_at else "",
                "考试状态": status_label,
                "阅卷状态": grading,
                "成绩是否最终": "否" if grading == "待阅卷" else "是",
            }
        )
    return rows


HEADERS = [
    "身份证号",
    "班级",
    "手机号",
    "姓名",
    "考试名称",
    "考试总分",
    "实际得分",
    "正确率",
    "开始时间",
    "提交时间",
    "考试状态",
    "阅卷状态",
    "成绩是否最终",
]


def write_csv(rows: list[dict], path: Path) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=HEADERS)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_xlsx(rows: list[dict], path: Path) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "scores"
    sheet.append(HEADERS)
    for row in rows:
        sheet.append([row.get(header, "") for header in HEADERS])
    workbook.save(path)


@router.post("/admin/exams/{exam_id}/export")
def create_score_export(
    exam_id: int,
    format: str = Query("xlsx", pattern="^(xlsx|csv)$"),
    class_id: int | None = Query(default=None, ge=1),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    exam = db.get(Exam, exam_id)
    if exam is None or exam.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="Exam not found")

    rows = build_score_rows(db, exam, class_id)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    file_name = f"exam_{exam_id}_scores_{stamp}.{format}"
    storage_key = new_storage_key("export", f".{format}")
    path = export_dir() / storage_key
    if format == "csv":
        write_csv(rows, path)
    else:
        write_xlsx(rows, path)

    job = ScoreExportJob(
        exam_id=exam.id,
        org_id=exam.org_id,
        created_by=admin.id,
        format=format,
        class_id=class_id,
        status="READY",
        file_name=file_name,
        storage_key=storage_key,
        row_count=len(rows),
        created_at=datetime.now(timezone.utc),
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return {
        "id": job.id,
        "exam_id": job.exam_id,
        "format": job.format,
        "status": job.status,
        "file_name": job.file_name,
        "row_count": job.row_count,
        "created_at": job.created_at,
        "download_url": f"/api/admin/export-jobs/{job.id}/download",
    }


@router.get("/admin/export-jobs/{job_id}")
def get_export_job(
    job_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    job = db.get(ScoreExportJob, job_id)
    if job is None or job.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="Export job not found")
    return {
        "id": job.id,
        "exam_id": job.exam_id,
        "format": job.format,
        "status": job.status,
        "file_name": job.file_name,
        "row_count": job.row_count,
        "created_at": job.created_at,
        "download_url": f"/api/admin/export-jobs/{job.id}/download",
    }


@router.get("/admin/export-jobs/{job_id}/download")
def download_export_job(
    job_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    job = db.get(ScoreExportJob, job_id)
    if job is None or job.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="Export job not found")
    path = export_dir() / job.storage_key
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Export file missing")
    media = (
        "text/csv"
        if job.format == "csv"
        else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )
    return FileResponse(path, media_type=media, filename=job.file_name)

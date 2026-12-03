"""Export grade roster + paper detail for one exam (optional class filter).

Designed for thousands of students per exam:
- Reconcile roster once before export
- Stream grade rows in chunks
- Load answers only for attempts in the current chunk
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

from openpyxl import Workbook
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .attempt_models import AttemptAnswer
from .attempt_routes import load_exam_content
from .exam_models import Exam, ScoreExportJob
from .grade_models import StudentExamGrade
from .grade_reconcile import reconcile_exam_grades
from .org_models import Student
from .storage import export_dir, new_storage_key

CHUNK = 400
MAX_EXPORT_ROWS = 8000

SUMMARY_HEADERS = [
    "身份证号",
    "班级",
    "手机号",
    "姓名",
    "学号",
    "学校",
    "专业",
    "考试名称",
    "成绩",
    "满分",
    "状态",
    "备注",
    "交卷时间",
    "作答编号",
]

DETAIL_HEADERS = [
    "身份证号",
    "班级",
    "手机号",
    "姓名",
    "学号",
    "考试名称",
    "题号",
    "题型",
    "题目标题",
    "题干",
    "学生答案",
    "参考答案",
    "得分",
    "满分",
    "是否正确",
    "阅卷备注",
    "状态",
]


def _status_label(row: StudentExamGrade) -> str:
    if row.scoring_status == "ABSENT" or row.attempt_status == "ABSENT":
        return "未考试"
    if row.scoring_status == "PENDING_GRADE":
        return "待阅卷"
    if row.scoring_status == "PUBLISHED":
        return "已公布"
    if row.attempt_status == "TIMED_OUT":
        return "超时交卷"
    return "已交卷"


def _fmt_answer(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False)
    return str(value)


def _stem_preview(content: str | None, limit: int = 200) -> str:
    text = (content or "").replace("\r\n", "\n").strip()
    if len(text) <= limit:
        return text
    return text[: limit - 1] + "…"


def build_grade_export_workbook(
    db: Session,
    exam: Exam,
    *,
    class_id: int | None = None,
) -> tuple[Workbook, int]:
    reconcile_exam_grades(db, exam, force=False, only_if_closed=True)

    filters = [
        StudentExamGrade.org_id == exam.org_id,
        StudentExamGrade.exam_id == exam.id,
    ]
    if class_id is not None:
        filters.append(StudentExamGrade.class_id == class_id)

    total_count = int(
        db.scalar(
            select(func.count()).select_from(StudentExamGrade).where(*filters)
        )
        or 0
    )
    if total_count > MAX_EXPORT_ROWS:
        raise ValueError(f"导出人数超过上限 {MAX_EXPORT_ROWS}，请按班级分批导出")
    if total_count == 0:
        raise ValueError("当前考试/班级下没有可导出的成绩记录")

    paper_rows, snapshots = load_exam_content(db, exam.id)
    paper_meta = []
    for link, question in paper_rows:
        snap = snapshots.get(link.id)
        paper_meta.append(
            {
                "exam_question_id": link.id,
                "position": link.position,
                "score": link.score,
                "type": snap.type if snap else question.type,
                "title": snap.title if snap else question.title,
                "content": snap.content if snap else question.content,
                "answer": snap.answer if snap else question.answer,
            }
        )

    wb = Workbook()
    summary = wb.active
    summary.title = "成绩汇总"
    summary.append(SUMMARY_HEADERS)
    detail = wb.create_sheet("答卷明细")
    detail.append(DETAIL_HEADERS)

    after_id = 0
    exported = 0
    while True:
        grades = db.scalars(
            select(StudentExamGrade)
            .where(*filters, StudentExamGrade.id > after_id)
            .order_by(StudentExamGrade.id)
            .limit(CHUNK)
        ).all()
        if not grades:
            break
        after_id = grades[-1].id
        exported += len(grades)

        user_ids = [g.user_id for g in grades]
        students = {
            s.user_id: s
            for s in db.scalars(select(Student).where(Student.user_id.in_(user_ids))).all()
        }

        attempt_ids = [g.attempt_id for g in grades if g.attempt_id]
        answers_by_attempt: dict[int, dict[int, AttemptAnswer]] = {}
        if attempt_ids:
            for item in db.scalars(
                select(AttemptAnswer).where(AttemptAnswer.attempt_id.in_(attempt_ids))
            ).all():
                answers_by_attempt.setdefault(item.attempt_id, {})[
                    item.exam_question_id
                ] = item

        for grade in grades:
            student = students.get(grade.user_id)
            id_card = (student.id_card if student and student.id_card else "") or ""
            phone = (student.phone if student and student.phone else "") or ""
            # Prefer live roster name; fall back to projection (never login username).
            display_name = (
                (student.real_name if student and student.real_name else None)
                or grade.student_name
                or ""
            )
            status = _status_label(grade)
            score_cell = (
                ""
                if grade.scoring_status == "ABSENT" or grade.total_score is None
                else grade.total_score
            )
            submitted = (
                grade.submitted_at.isoformat() if grade.submitted_at else ""
            )
            summary.append(
                [
                    id_card,
                    grade.class_name or "",
                    phone,
                    display_name,
                    grade.student_no,
                    grade.school_name or "",
                    grade.major_name or "",
                    grade.exam_title or exam.title,
                    score_cell,
                    grade.max_score,
                    status,
                    grade.remark or "",
                    submitted,
                    grade.attempt_id or "",
                ]
            )

            if grade.attempt_id is None or grade.scoring_status == "ABSENT":
                detail.append(
                    [
                        id_card,
                        grade.class_name or "",
                        phone,
                        display_name,
                        grade.student_no,
                        grade.exam_title or exam.title,
                        "",
                        "",
                        "",
                        "",
                        "",
                        "",
                        "",
                        grade.max_score,
                        "",
                        "",
                        "未考试",
                    ]
                )
                continue

            by_q = answers_by_attempt.get(grade.attempt_id, {})
            for q in paper_meta:
                ans = by_q.get(q["exam_question_id"])
                detail.append(
                    [
                        id_card,
                        grade.class_name or "",
                        phone,
                        display_name,
                        grade.student_no,
                        grade.exam_title or exam.title,
                        q["position"],
                        q["type"],
                        q["title"],
                        _stem_preview(q["content"]),
                        _fmt_answer(ans.answer if ans else None),
                        _fmt_answer(q["answer"]),
                        "" if ans is None or ans.earned_score is None else ans.earned_score,
                        q["score"],
                        ""
                        if ans is None or ans.is_correct is None
                        else ("是" if ans.is_correct else "否"),
                        (ans.grader_comment if ans and ans.grader_comment else ""),
                        status,
                    ]
                )

    # Paper key sheet (one row per question) for teachers.
    paper = wb.create_sheet("试卷结构")
    paper.append(["题号", "题型", "题目标题", "满分", "题干", "参考答案"])
    for q in paper_meta:
        paper.append(
            [
                q["position"],
                q["type"],
                q["title"],
                q["score"],
                _stem_preview(q["content"], 500),
                _fmt_answer(q["answer"]),
            ]
        )

    return wb, exported


def create_exam_grade_export_job(
    db: Session,
    *,
    exam: Exam,
    admin_id: int,
    class_id: int | None = None,
) -> ScoreExportJob:
    wb, row_count = build_grade_export_workbook(db, exam, class_id=class_id)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    class_part = f"_class{class_id}" if class_id else ""
    file_name = f"exam_{exam.id}_grades{class_part}_{stamp}.xlsx"
    storage_key = new_storage_key("export", ".xlsx")
    path: Path = export_dir() / storage_key
    wb.save(path)

    job = ScoreExportJob(
        exam_id=exam.id,
        org_id=exam.org_id,
        created_by=admin_id,
        format="xlsx",
        class_id=class_id,
        status="READY",
        file_name=file_name,
        storage_key=storage_key,
        row_count=row_count,
        created_at=datetime.now(timezone.utc),
    )
    db.add(job)
    db.flush()
    return job

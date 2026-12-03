"""Parse Excel paper templates into the unified ParsedDocument DTO."""

from __future__ import annotations

import secrets
from io import BytesIO

from fastapi import HTTPException
from openpyxl import load_workbook
from sqlalchemy.orm import Session

from .models import User
from .paper_import_dto import ParsedDocument, ParsedPaperMeta, ParsedQuestion
from .paper_import_template import PAPER_META_SHEET
from .question_import import (
    _parse_excel_bytes,
    _unpack_excel_upload,
    annotate_duplicates,
)
from .question_import_parse import TITLE_PLACEHOLDER, content_fingerprint


def _parse_paper_meta_from_xlsx(xlsx_bytes: bytes) -> ParsedPaperMeta:
    try:
        workbook = load_workbook(BytesIO(xlsx_bytes), read_only=True, data_only=True)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=422, detail="Excel 文件无法读取") from exc
    try:
        if PAPER_META_SHEET not in workbook.sheetnames:
            return ParsedPaperMeta()
        ws = workbook[PAPER_META_SHEET]
        mapping: dict[str, object] = {}
        for row in ws.iter_rows(min_row=1, max_col=2, values_only=True):
            key = str(row[0] or "").strip()
            if not key or key in {"字段", "项目", "名称"}:
                continue
            mapping[key] = row[1]
    finally:
        workbook.close()

    def _text(*keys: str) -> str | None:
        for key in keys:
            value = mapping.get(key)
            if value is None:
                continue
            text = str(value).strip()
            if text:
                return text
        return None

    def _int(*keys: str) -> int | None:
        text = _text(*keys)
        if text is None:
            return None
        try:
            return int(float(text))
        except ValueError:
            return None

    return ParsedPaperMeta(
        title=_text("试卷名称", "标题", "考试名称", "title"),
        description=_text("说明", "描述", "description"),
        course=_text("课程", "科目", "course"),
        duration_minutes=_int("考试时长分钟", "考试时长", "时长", "duration_minutes"),
        total_score=_int("总分", "满分", "total_score"),
    )


def excel_rows_to_parsed_questions(rows: list[dict]) -> list[ParsedQuestion]:
    questions: list[ParsedQuestion] = []
    for index, row in enumerate(rows, start=1):
        title = str(row.get("title") or "").strip() or TITLE_PLACEHOLDER
        content = str(row.get("content") or "")
        answer = row.get("answer")
        qtype = str(row.get("type") or "SINGLE_CHOICE")
        score_raw = row.get("score")
        try:
            score = max(1, int(score_raw)) if score_raw is not None else 5
        except (TypeError, ValueError):
            score = 5
        warnings = list(row.get("warnings") or [])
        if title == TITLE_PLACEHOLDER:
            warnings.append("标题待补充")
        digest = row.get("content_hash") or content_fingerprint(
            question_type=qtype,
            title=title,
            content=content,
            answer=answer,
        )
        questions.append(
            ParsedQuestion(
                client_key=f"xlsx-{index}-{secrets.token_hex(3)}",
                source_number=str(row.get("question_code") or index),
                group_name=None,
                question_code=str(row.get("question_code") or f"EX-{index}")[:40],
                type=qtype,
                title=title,
                content=content,
                difficulty=str(row.get("difficulty") or "MEDIUM"),
                answer=answer,
                explanation=row.get("explanation"),
                score=score,
                tag_ids=list(row.get("tag_ids") or []),
                tag_hints=[],
                programming=row.get("programming"),
                content_hash=digest,
                parse_status="needs_review" if warnings else "recognized",
                warnings=warnings,
                raw_text=None,
                selected=True,
                is_duplicate=bool(row.get("is_duplicate")),
                duplicate_of_id=row.get("duplicate_of_id"),
                duplicate_of_code=row.get("duplicate_of_code"),
                force_import=bool(row.get("force_import")),
            )
        )
    return questions


def preview_exam_excel(
    *,
    content: bytes,
    filename: str,
    db: Session,
    admin: User,
) -> ParsedDocument:
    xlsx_bytes, _assets, pack_warnings = _unpack_excel_upload(content, filename)
    paper = _parse_paper_meta_from_xlsx(xlsx_bytes)
    parsed = _parse_excel_bytes(xlsx_bytes, db, admin=admin)
    if not parsed["questions"]:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "没有可导入的题目",
                "errors": parsed.get("errors") or [],
            },
        )
    annotated = annotate_duplicates(db, parsed["questions"])
    questions = excel_rows_to_parsed_questions(annotated["questions"])
    warnings = [
        *pack_warnings,
        *(parsed.get("detail_warnings") or []),
        *(parsed.get("errors") or []),
    ]
    if not paper.title:
        warnings.append("未填写「试卷信息.试卷名称」，确认导入时将使用默认标题")
    document = ParsedDocument(
        source_name=filename,
        source_format="xlsx",
        paper=paper,
        questions=questions,
        warnings=warnings,
        unrecognized_blocks=[],
        duplicate_count=annotated["duplicate_count"],
        importable_count=annotated["importable_count"],
    )
    return document

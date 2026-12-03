"""Paper import: Excel (preferred) + Word/PDF preview, bank/exam commit."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from urllib.parse import quote
from zipfile import BadZipFile, ZipFile

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .models import User
from .paper_import_dto import BankCommitIn, ExamCommitIn, ParsedDocument
from .paper_import_excel import preview_exam_excel
from .paper_import_parse import lines_to_parsed_document
from .paper_import_service import annotate_document_duplicates, commit_bank, commit_exam
from .paper_import_template import build_exam_excel_template
from .question_import import (
    _convert_doc_to_docx,
    build_tag_tree,
    extract_docx_lines,
    normalize_tag_path,
)
from .question_models import Tag
from .security import require_admin

router = APIRouter(prefix="/import/word", tags=["word-paper-import"])

DOCX = {".docx"}
DOC = {".doc"}
PDF = {".pdf"}
TEXT = {".txt", ".md"}
EXCEL = {".xlsx", ".zip"}


def _max_bytes() -> int:
    return int(settings.max_upload_bytes)


@router.get("/limits")
def import_limits(admin=Depends(require_admin)):
    _ = admin
    return {
        "max_upload_bytes": _max_bytes(),
        "allowed_extensions": [".xlsx", ".zip", ".docx", ".doc", ".pdf", ".txt", ".md"],
        "preferred_extensions": [".xlsx"],
        "notes": [
            "推荐下载「Excel 试卷模板」：按题型分表，标签用一级/二级下拉选择",
            "也可上传 Word/PDF/文本试卷；标签需在预览页手选",
            "试卷题目会同步写入题库并创建草稿考试；学生交卷后可「试卷练习」",
        ],
    }


@router.get("/template")
def download_paper_import_template(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    _ = admin
    tags = db.scalars(
        select(Tag).where(Tag.is_active.is_(True)).order_by(Tag.full_path.asc(), Tag.id.asc())
    ).all()
    tree = build_tag_tree(list(tags))
    paths = [normalize_tag_path(tag.full_path or tag.name) for tag in tags]
    buf = build_exam_excel_template(tag_paths=paths, tag_tree=tree)
    filename = "试卷导入模板.xlsx"
    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": (
                'attachment; filename="paper-import-template.xlsx"; '
                f"filename*=UTF-8''{quote(filename)}"
            )
        },
    )


def _read_upload(file: UploadFile, content: bytes) -> None:
    if len(content) > _max_bytes():
        raise HTTPException(status_code=413, detail=f"文件不能超过 {_max_bytes()} 字节")
    if not content:
        raise HTTPException(status_code=422, detail="文件内容为空")


def _preview_bytes(content: bytes, filename: str, db: Session, admin) -> ParsedDocument:
    suffix = Path(filename).suffix.lower()
    if suffix in EXCEL:
        document = preview_exam_excel(
            content=content, filename=filename, db=db, admin=admin
        )
        db.commit()
        return document

    warnings: list[str] = []
    if suffix in DOCX:
        try:
            with ZipFile(BytesIO(content)) as archive:
                if "word/document.xml" not in archive.namelist():
                    raise HTTPException(status_code=422, detail="文件不是有效的 .docx 文档")
        except BadZipFile as exc:
            raise HTTPException(status_code=422, detail="文件不是有效的 .docx 文档") from exc
        lines, extract_warnings = extract_docx_lines(content, db=db, admin=admin)
        warnings.extend(extract_warnings)
        source_format = "docx"
    elif suffix in TEXT:
        for encoding in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
            try:
                text = content.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise HTTPException(status_code=422, detail="文本文件编码无法识别")
        lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        source_format = "txt"
    elif suffix in PDF:
        try:
            from pypdf import PdfReader
        except ImportError as exc:
            raise HTTPException(status_code=500, detail="服务器未安装 pypdf") from exc
        try:
            reader = PdfReader(BytesIO(content))
            text = "\n".join((page.extract_text() or "") for page in reader.pages)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=422, detail="PDF 无法读取") from exc
        if not text.strip():
            raise HTTPException(status_code=422, detail="PDF 中没有可提取文本")
        lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        warnings.append("PDF 文本提取可能打乱换行，请仔细校对")
        source_format = "pdf"
    elif suffix in DOC:
        docx_bytes = _convert_doc_to_docx(content)
        lines, extract_warnings = extract_docx_lines(docx_bytes, db=db, admin=admin)
        warnings.extend(["已通过 LibreOffice 将 .doc 转换为 .docx 再解析", *extract_warnings])
        source_format = "doc"
    else:
        raise HTTPException(
            status_code=422,
            detail="请上传 .xlsx（推荐）或 .docx/.doc/.pdf/.txt",
        )

    try:
        document = lines_to_parsed_document(
            lines,
            source_name=filename,
            source_format=source_format,
            extra_warnings=warnings,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    document = annotate_document_duplicates(db, document)
    db.commit()
    return document


@router.post("/preview", response_model=ParsedDocument)
async def preview_word(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin=Depends(require_admin),
):
    if not file.filename:
        raise HTTPException(status_code=422, detail="请上传文件")
    content = await file.read(_max_bytes() + 1)
    _read_upload(file, content)
    return _preview_bytes(content, file.filename, db, admin)


@router.post("/commit-bank")
def commit_word_bank(
    payload: BankCommitIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    return commit_bank(db, payload, admin)


@router.post("/commit-exam")
def commit_word_exam(
    payload: ExamCommitIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    return commit_exam(db, payload, admin)

"""Excel template and transactional bulk question import."""
from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
import json
import mimetypes
import re
import shutil
import subprocess
import tempfile
from pathlib import Path
from urllib.parse import quote
from xml.etree import ElementTree as ET
from zipfile import BadZipFile, ZipFile

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from fastapi.responses import StreamingResponse
from openpyxl import Workbook, load_workbook
from openpyxl.utils import get_column_letter
from openpyxl.utils.exceptions import InvalidFileException
from openpyxl.workbook.defined_name import DefinedName
from openpyxl.worksheet.datavalidation import DataValidation
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import settings
from .db import get_db
from .media_routes import asset_ref
from .models import User
from .question_import_parse import (
    OPTION_LINE,
    TITLE_PLACEHOLDER,
    content_fingerprint,
    match_question_start,
    parse_plain_lines,
)
from .question_models import (
    ProgrammingProblem,
    Question,
    QuestionAsset,
    QuestionImportBatch,
    QuestionImportReview,
    QuestionTag,
    Tag,
    TestCase,
)
from .question_routes import require_tags
from .question_schemas import QuestionIn
from .security import require_admin
from .storage import new_storage_key

router = APIRouter(prefix="/questions/import", tags=["question-import"])
# Internal English keys (normalize_row / DB). Excel template uses Chinese headers.
# tag_level1 + tag_level2 replace flat "tags" in the new template; legacy "tags" still accepted.
HEADERS = [
    "question_code",
    "type",
    "title",
    "content",
    "difficulty",
    "answer",
    "explanation",
    "tag_level1",
    "tag_level2",
    "prog_languages",
    "prog_time_ms",
    "prog_memory_kb",
    "prog_sample_in",
    "prog_sample_out",
]
CHINESE_HEADERS = [
    "题号",
    "题型",
    "标题",
    "题干",
    "难度",
    "答案",
    "解析",
    "一级标签",
    "二级标签",
    "允许语言",
    "时间限制毫秒",
    "内存限制KB",
    "样例输入",
    "样例输出",
]
LEGACY_HEADERS = [
    "question_code",
    "type",
    "title",
    "content",
    "difficulty",
    "answer",
    "explanation",
    "tags",
    "programming_json",
]
LEGACY_CHINESE_HEADERS = ["题号", "题型", "标题", "题干", "难度", "答案", "解析", "标签", "编程配置"]
# Hidden helper column on the official「题目」sheet (cascade key); not part of the data schema.
HELPER_HEADER_LABELS = frozenset({"联动键（勿改）", "联动键"})
OPTION_COLUMN_KEYS = ("option_a", "option_b", "option_c", "option_d", "option_e", "option_f")
OPTION_COLUMN_LETTERS = ("A", "B", "C", "D", "E", "F")
BLANK_COLUMN_KEYS = ("blank_1", "blank_2", "blank_3", "blank_4")
HEADER_ALIASES = {
    **{key: key for key in HEADERS},
    **{key: key for key in LEGACY_HEADERS},
    **{key: key for key in OPTION_COLUMN_KEYS},
    **{key: key for key in BLANK_COLUMN_KEYS},
    **dict(zip(CHINESE_HEADERS, HEADERS, strict=True)),
    **dict(zip(LEGACY_CHINESE_HEADERS, LEGACY_HEADERS, strict=True)),
    "编程配置": "programming_json",
    # Design-scheme English columns (multi-sheet questions sheet).
    "external_id": "question_code",
    "question_type": "type",
    "stem": "content",
    "correct_answer": "answer",
    "正确答案": "answer",
    "参考答案": "answer",
    "选项A": "option_a",
    "选项B": "option_b",
    "选项C": "option_c",
    "选项D": "option_d",
    "选项E": "option_e",
    "选项F": "option_f",
    "空1答案": "blank_1",
    "空2答案": "blank_2",
    "空3答案": "blank_3",
    "空4答案": "blank_4",
    "题干图片": "stem_images",
    "图片": "stem_images",
    "图片路径": "stem_images",
    "images": "stem_images",
    "stem_images": "stem_images",
    "分值": "score",
    "score": "score",
    "本题分值": "score",
}
# Per-type official sheets: type is implied by sheet name (no 题型 column).
TYPE_SHEET_ORDER = ["单选题", "多选题", "判断题", "填空题", "编程题", "问答题"]
TYPE_SHEET_TYPES = {
    "单选题": "SINGLE_CHOICE",
    "多选题": "MULTIPLE_CHOICE",
    "判断题": "TRUE_FALSE",
    "填空题": "FILL_BLANK",
    "编程题": "PROGRAMMING",
    "问答题": "SHORT_ANSWER",
}
CHOICE_SHEET_HEADERS_ZH = [
    "题号",
    "标题",
    "题干",
    "题干图片",
    "难度",
    "选项A",
    "选项B",
    "选项C",
    "选项D",
    "选项E",
    "选项F",
    "正确答案",
    "解析",
    "一级标签",
    "二级标签",
]
CHOICE_SHEET_HEADERS = [
    "question_code",
    "title",
    "content",
    "stem_images",
    "difficulty",
    "option_a",
    "option_b",
    "option_c",
    "option_d",
    "option_e",
    "option_f",
    "answer",
    "explanation",
    "tag_level1",
    "tag_level2",
]
TRUE_FALSE_SHEET_HEADERS_ZH = [
    "题号",
    "标题",
    "题干",
    "题干图片",
    "难度",
    "正确答案",
    "解析",
    "一级标签",
    "二级标签",
]
TRUE_FALSE_SHEET_HEADERS = [
    "question_code",
    "title",
    "content",
    "stem_images",
    "difficulty",
    "answer",
    "explanation",
    "tag_level1",
    "tag_level2",
]
FILL_SHEET_HEADERS_ZH = [
    "题号",
    "标题",
    "题干",
    "题干图片",
    "难度",
    "空1答案",
    "空2答案",
    "空3答案",
    "空4答案",
    "解析",
    "一级标签",
    "二级标签",
]
FILL_SHEET_HEADERS = [
    "question_code",
    "title",
    "content",
    "stem_images",
    "difficulty",
    "blank_1",
    "blank_2",
    "blank_3",
    "blank_4",
    "explanation",
    "tag_level1",
    "tag_level2",
]
PROGRAMMING_SHEET_HEADERS_ZH = [
    "题号",
    "标题",
    "题干",
    "题干图片",
    "难度",
    "允许语言",
    "时间限制毫秒",
    "内存限制KB",
    "样例输入",
    "样例输出",
    "解析",
    "一级标签",
    "二级标签",
]
PROGRAMMING_SHEET_HEADERS = [
    "question_code",
    "title",
    "content",
    "stem_images",
    "difficulty",
    "prog_languages",
    "prog_time_ms",
    "prog_memory_kb",
    "prog_sample_in",
    "prog_sample_out",
    "explanation",
    "tag_level1",
    "tag_level2",
]
SHORT_ANSWER_SHEET_HEADERS_ZH = [
    "题号",
    "标题",
    "题干",
    "题干图片",
    "难度",
    "参考答案",
    "解析",
    "一级标签",
    "二级标签",
]
SHORT_ANSWER_SHEET_HEADERS = [
    "question_code",
    "title",
    "content",
    "stem_images",
    "difficulty",
    "answer",
    "explanation",
    "tag_level1",
    "tag_level2",
]
TYPE_SHEET_HEADERS = {
    "单选题": (CHOICE_SHEET_HEADERS_ZH, CHOICE_SHEET_HEADERS),
    "多选题": (CHOICE_SHEET_HEADERS_ZH, CHOICE_SHEET_HEADERS),
    "判断题": (TRUE_FALSE_SHEET_HEADERS_ZH, TRUE_FALSE_SHEET_HEADERS),
    "填空题": (FILL_SHEET_HEADERS_ZH, FILL_SHEET_HEADERS),
    "编程题": (PROGRAMMING_SHEET_HEADERS_ZH, PROGRAMMING_SHEET_HEADERS),
    "问答题": (SHORT_ANSWER_SHEET_HEADERS_ZH, SHORT_ANSWER_SHEET_HEADERS),
}
PROG_LANGUAGE_CHOICES_ZH = ["C语言", "C++", "C语言；C++", "Python 3", "C语言；C++；Python 3"]
PROG_TIME_CHOICES = ["1000", "2000", "3000", "5000"]
PROG_MEMORY_CHOICES = ["65536", "131072", "262144"]
PROG_LANGUAGE_ALIASES = {
    "c": "c",
    "c语言": "c",
    "cpp": "cpp",
    "c++": "cpp",
    "python": "python3",
    "python3": "python3",
    "python 3": "python3",
}
DEFAULT_PROG_LANGUAGES = ["c"]
TYPE_ALIASES = {
    "SINGLE_CHOICE": "SINGLE_CHOICE",
    "MULTIPLE_CHOICE": "MULTIPLE_CHOICE",
    "TRUE_FALSE": "TRUE_FALSE",
    "FILL_BLANK": "FILL_BLANK",
    "PROGRAMMING": "PROGRAMMING",
    "SHORT_ANSWER": "SHORT_ANSWER",
    "single_choice": "SINGLE_CHOICE",
    "multiple_choice": "MULTIPLE_CHOICE",
    "true_false": "TRUE_FALSE",
    "fill_blank": "FILL_BLANK",
    "programming": "PROGRAMMING",
    "short_answer": "SHORT_ANSWER",
    "单选": "SINGLE_CHOICE",
    "单选题": "SINGLE_CHOICE",
    "选择题": "SINGLE_CHOICE",
    "多选": "MULTIPLE_CHOICE",
    "多选题": "MULTIPLE_CHOICE",
    "判断": "TRUE_FALSE",
    "判断题": "TRUE_FALSE",
    "填空": "FILL_BLANK",
    "填空题": "FILL_BLANK",
    "编程": "PROGRAMMING",
    "编程题": "PROGRAMMING",
    "程序题": "PROGRAMMING",
    "问答": "SHORT_ANSWER",
    "问答题": "SHORT_ANSWER",
    "简答": "SHORT_ANSWER",
    "简答题": "SHORT_ANSWER",
}
DIFFICULTY_ALIASES = {
    "EASY": "EASY",
    "MEDIUM": "MEDIUM",
    "HARD": "HARD",
    "easy": "EASY",
    "medium": "MEDIUM",
    "hard": "HARD",
    "简单": "EASY",
    "易": "EASY",
    "中等": "MEDIUM",
    "中": "MEDIUM",
    "困难": "HARD",
    "难": "HARD",
}
DETAIL_SHEET_NAMES = {
    "options": frozenset({"选项", "选择题选项", "options"}),
    "fill_answers": frozenset({"填空答案", "fill_answers"}),
    "program_cases": frozenset({"编程用例", "测试用例", "program_cases"}),
    "qa_rubrics": frozenset({"问答评分", "评分标准", "qa_rubrics"}),
}
OPTIONS_HEADERS = ["question_code", "option_key", "option_content", "is_correct", "sort_order"]
OPTIONS_HEADERS_ZH = ["题号", "选项编号", "选项内容", "是否正确", "排序"]
FILL_HEADERS = ["question_code", "blank_index", "acceptable_answers", "match_mode", "case_sensitive"]
FILL_HEADERS_ZH = ["题号", "空序号", "可接受答案", "匹配方式", "区分大小写"]
CASE_HEADERS = ["question_code", "input_data", "expected_output", "score_weight", "is_hidden"]
CASE_HEADERS_ZH = ["题号", "输入", "期望输出", "分值权重", "是否隐藏"]
RUBRIC_HEADERS = ["question_code", "criterion", "points", "reference_answer"]
RUBRIC_HEADERS_ZH = ["题号", "评分点", "分值", "参考内容"]
DETAIL_HEADER_ALIASES = {
    **{key: key for key in OPTIONS_HEADERS + FILL_HEADERS + CASE_HEADERS + RUBRIC_HEADERS},
    **dict(zip(OPTIONS_HEADERS_ZH, OPTIONS_HEADERS, strict=True)),
    **dict(zip(FILL_HEADERS_ZH, FILL_HEADERS, strict=True)),
    **dict(zip(CASE_HEADERS_ZH, CASE_HEADERS, strict=True)),
    **dict(zip(RUBRIC_HEADERS_ZH, RUBRIC_HEADERS, strict=True)),
    "external_id": "question_code",
    "option_key": "option_key",
    "option_content": "option_content",
    "is_correct": "is_correct",
    "sort_order": "sort_order",
    "blank_index": "blank_index",
    "acceptable_answers": "acceptable_answers",
    "score_weight": "score_weight",
    "is_hidden": "is_hidden",
    "criterion": "criterion",
    "points": "points",
    "reference_answer": "reference_answer",
    "input_data": "input_data",
    "expected_output": "expected_output",
}
TYPE_CHOICES_ZH = ["单选题", "多选题", "判断题", "填空题", "编程题", "问答题"]
DIFFICULTY_CHOICES_ZH = ["简单", "中等", "困难"]
MAX_UPLOAD_BYTES = int(settings.max_upload_bytes)
MAX_ROWS = 2000
TEXT_EXTENSIONS = {".txt", ".md"}
DOCX_EXTENSIONS = {".docx"}
DOC_EXTENSIONS = {".doc"}
PDF_EXTENSIONS = {".pdf"}
PREVIEW_EXTENSIONS = TEXT_EXTENSIONS | DOCX_EXTENSIONS | DOC_EXTENSIONS | PDF_EXTENSIONS
IMAGE_CONTENT_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".gif": "image/gif",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
}


def normalize_tag_path(value: str) -> str:
    """Normalize Excel/path tags to the same form as Tag.full_path."""
    parts = [part.strip() for part in str(value).replace("／", "/").split("/") if part.strip()]
    return " / ".join(parts)


def resolve_tag_ids(db: Session, tag_refs: list[str]) -> tuple[list[int], list[str]]:
    """Resolve tag names or paths to IDs. Prefer full_path, then unique leaf name."""
    if not tag_refs:
        return [], []
    tags = db.scalars(select(Tag)).all()
    by_path = {normalize_tag_path(tag.full_path or tag.name): tag for tag in tags}
    by_name: dict[str, list[Tag]] = {}
    for tag in tags:
        by_name.setdefault(tag.name.strip(), []).append(tag)

    tag_ids: list[int] = []
    errors: list[str] = []
    seen: set[int] = set()
    for raw in tag_refs:
        key = normalize_tag_path(raw)
        tag = by_path.get(key)
        if tag is None and "/" not in raw.replace("／", "/"):
            matches = by_name.get(raw.strip(), [])
            if len(matches) == 1:
                tag = matches[0]
            elif len(matches) > 1:
                paths = ", ".join(normalize_tag_path(item.full_path or item.name) for item in matches)
                errors.append(f"标签名称重复，请使用完整路径：{raw}（候选：{paths}）")
                continue
        if tag is None:
            errors.append(f"标签不存在：{raw}（请先在标签管理中创建，可用名称或完整路径）")
            continue
        if not tag.is_active:
            errors.append(f"标签已停用：{tag.full_path or tag.name}")
            continue
        if tag.id not in seen:
            seen.add(tag.id)
            tag_ids.append(tag.id)
    return tag_ids, errors


def _store_image_asset(
    db: Session,
    *,
    admin: User,
    data: bytes,
    original_name: str,
    content_type: str,
) -> str:
    suffix = Path(original_name).suffix.lower() or mimetypes.guess_extension(content_type) or ".bin"
    if suffix not in IMAGE_CONTENT_TYPES and content_type not in IMAGE_CONTENT_TYPES.values():
        content_type = content_type or "application/octet-stream"
    key = new_storage_key("img", suffix if suffix.startswith(".") else f".{suffix}")
    asset = QuestionAsset(
        question_id=None,
        org_id=admin.org_id,
        created_by=admin.id,
        storage_key=key,
        original_name=(original_name or key)[:255],
        content_type=content_type or "application/octet-stream",
        size_bytes=len(data),
        data=data,
        created_at=datetime.now(timezone.utc),
    )
    db.add(asset)
    db.flush()
    return asset_ref(asset.storage_key)


def _paragraph_image_refs(paragraph, document, db: Session, admin: User) -> list[str]:
    refs: list[str] = []
    blips = paragraph._element.xpath(".//*[local-name()='blip']")
    for blip in blips:
        embed = blip.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed")
        if not embed:
            continue
        try:
            part = document.part.related_parts[embed]
        except KeyError:
            continue
        blob = part.blob
        if not blob:
            continue
        name = Path(part.partname).name if getattr(part, "partname", None) else f"image-{len(refs) + 1}.png"
        content_type = getattr(part, "content_type", None) or IMAGE_CONTENT_TYPES.get(Path(name).suffix.lower(), "image/png")
        refs.append(_store_image_asset(db, admin=admin, data=blob, original_name=name, content_type=content_type))
    return refs


def _paragraph_has_numbering(paragraph) -> bool:
    try:
        p_pr = paragraph._element.pPr
        return p_pr is not None and p_pr.numPr is not None
    except Exception:  # noqa: BLE001 - defensive against python-docx internals
        return False


def _numbering_key(paragraph) -> tuple[int, int] | None:
    try:
        num_pr = paragraph._element.pPr.numPr
        num_id = int(num_pr.numId.val) if num_pr.numId is not None else 0
        ilvl = int(num_pr.ilvl.val) if num_pr.ilvl is not None else 0
        return num_id, ilvl
    except Exception:  # noqa: BLE001
        return None


def _looks_like_stem_or_option(text: str) -> bool:
    if match_question_start(text) or OPTION_LINE.match(text):
        return True
    if len(text) < 8:
        return False
    return bool(
        re.search(r"[？?]|[（(]\s*[)）]|以下|下列|哪个|哪些|正确|错误|\[.{1,12}\]", text)
    )


def _is_answer_card_row(cells: list[str]) -> bool:
    if not cells:
        return False
    head = cells[0].strip()
    if head in {"题号", "选项", "答案", "得分", "分值"}:
        return True
    # Rows that are mostly bare integers belong to answer cards, not stems.
    meaningful = [cell for cell in cells if cell.strip()]
    if len(meaningful) >= 3 and sum(1 for cell in meaningful if cell.isdigit()) >= len(meaningful) - 1:
        return True
    return False


def extract_docx_lines(content: bytes, db: Session | None = None, admin: User | None = None) -> tuple[list[str], list[str]]:
    try:
        document = Document(BytesIO(content))
    except (PackageNotFoundError, ValueError, OSError, BadZipFile) as exc:
        raise HTTPException(status_code=422, detail="Word 文件无法读取，请上传有效的 .docx 文件") from exc

    warnings: list[str] = []
    lines: list[str] = []
    image_total = 0
    numbering_counters: dict[tuple[int, int], int] = {}
    numbering_applied = 0

    for paragraph in document.paragraphs:
        text = re.sub(r"[\xa0\u3000]+", " ", paragraph.text)
        text = re.sub(r"\s+", " ", text).strip()
        image_refs: list[str] = []
        if db is not None and admin is not None:
            image_refs = _paragraph_image_refs(paragraph, document, db, admin)
            image_total += len(image_refs)

        if text and _paragraph_has_numbering(paragraph) and not match_question_start(text) and not OPTION_LINE.match(text):
            key = _numbering_key(paragraph)
            if key is not None and _looks_like_stem_or_option(text):
                numbering_counters[key] = numbering_counters.get(key, 0) + 1
                text = f"{numbering_counters[key]}. {text}"
                numbering_applied += 1

        if text:
            lines.append(text)
        for index, ref in enumerate(image_refs, start=1):
            lines.append(f"![题目图片]({ref})")
            if index == 1 and not text:
                warnings.append("识别到独立图片段落，已插入题干图片引用")

    table_lines = 0
    skipped_card_rows = 0
    for table in document.tables:
        for row in table.rows:
            cells = []
            seen_tc = set()
            for cell in row.cells:
                tc_id = id(cell._tc)
                if tc_id in seen_tc:
                    continue
                seen_tc.add(tc_id)
                cell_text = re.sub(r"[\xa0\u3000]+", " ", cell.text)
                cell_text = re.sub(r"\s+", " ", cell_text).strip()
                if cell_text:
                    cells.append(cell_text)
            if not cells:
                continue
            if _is_answer_card_row(cells):
                skipped_card_rows += 1
                continue
            # Prefer one cell per line when cells look like independent stems/options.
            if len(cells) == 1:
                lines.append(cells[0])
                table_lines += 1
            elif any(match_question_start(cell) or OPTION_LINE.match(cell) for cell in cells):
                lines.extend(cells)
                table_lines += len(cells)
            else:
                joined = " ".join(cells)
                if match_question_start(joined) or OPTION_LINE.match(joined) or len(joined) > 20:
                    lines.append(joined)
                    table_lines += 1

    if document.tables:
        if table_lines:
            warnings.append(f"已从表格提取 {table_lines} 行文本参与识别")
        elif skipped_card_rows:
            warnings.append(f"已跳过 {skipped_card_rows} 行答题卡表格")
        else:
            warnings.append(f"文档含 {len(document.tables)} 个表格，但未提取到可用文本")
    if numbering_applied:
        warnings.append(f"已根据 Word 自动编号补全 {numbering_applied} 处题号")
    if image_total:
        warnings.append(f"已提取 {image_total} 张图片并写入题干引用（asset://）")
    elif any("image" in rel.reltype for rel in document.part.rels.values()):
        warnings.append("文档含图片，但未能提取到段落内嵌图片，请在编辑时手动补充")
    return lines, warnings


def parse_docx(content: bytes, db: Session | None = None, admin: User | None = None) -> dict:
    lines, warnings = extract_docx_lines(content, db=db, admin=admin)
    try:
        result = parse_plain_lines(lines, source_label="Word 文档")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if len(result["questions"]) > MAX_ROWS:
        raise HTTPException(status_code=413, detail=f"最多支持 {MAX_ROWS} 道题目")
    result["warnings"] = [*warnings, *result.get("warnings", [])]
    return result


def parse_txt(content: bytes) -> dict:
    for encoding in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            text = content.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise HTTPException(status_code=422, detail="文本文件编码无法识别，请使用 UTF-8 或 GBK")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    try:
        result = parse_plain_lines(lines, source_label="文本文件")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    if len(result["questions"]) > MAX_ROWS:
        raise HTTPException(status_code=413, detail=f"最多支持 {MAX_ROWS} 道题目")
    return result


def parse_pdf(content: bytes) -> dict:
    try:
        from pypdf import PdfReader
    except ImportError as exc:
        raise HTTPException(status_code=500, detail="服务器未安装 pypdf，无法解析 PDF") from exc
    try:
        reader = PdfReader(BytesIO(content))
        pages = []
        for page in reader.pages:
            pages.append(page.extract_text() or "")
    except Exception as exc:  # noqa: BLE001 - PDF libraries raise many types
        raise HTTPException(status_code=422, detail="PDF 文件无法读取或已损坏") from exc
    text = "\n".join(pages)
    if not text.strip():
        raise HTTPException(status_code=422, detail="PDF 中没有可提取的文本（可能是扫描件）")
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    try:
        result = parse_plain_lines(lines, source_label="PDF 文档")
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    result["warnings"] = [
        "PDF 文本提取可能打乱换行与选项位置，请在确认页仔细核对",
        *result.get("warnings", []),
    ]
    if len(result["questions"]) > MAX_ROWS:
        raise HTTPException(status_code=413, detail=f"最多支持 {MAX_ROWS} 道题目")
    return result


def _convert_doc_to_docx(content: bytes) -> bytes:
    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise HTTPException(
            status_code=422,
            detail="服务器未安装 LibreOffice，无法直接解析 .doc。请另存为 .docx / .pdf / .txt 后再导入",
        )
    with tempfile.TemporaryDirectory(prefix="qimport-doc-") as tmp:
        source = Path(tmp) / "source.doc"
        source.write_bytes(content)
        try:
            completed = subprocess.run(
                [soffice, "--headless", "--convert-to", "docx", "--outdir", tmp, str(source)],
                check=False,
                capture_output=True,
                timeout=90,
            )
        except subprocess.TimeoutExpired as exc:
            raise HTTPException(status_code=422, detail=".doc 转换超时，请另存为 .docx 后再导入") from exc
        converted = Path(tmp) / "source.docx"
        if completed.returncode != 0 or not converted.is_file():
            detail = (completed.stderr or completed.stdout or b"").decode("utf-8", errors="ignore")[:200]
            raise HTTPException(
                status_code=422,
                detail=f".doc 转换失败，请另存为 .docx 后再导入。{detail}".strip(),
            )
        return converted.read_bytes()


def parse_doc(content: bytes, db: Session | None = None, admin: User | None = None) -> dict:
    docx_bytes = _convert_doc_to_docx(content)
    result = parse_docx(docx_bytes, db=db, admin=admin)
    result["warnings"] = ["已通过 LibreOffice 将 .doc 转换为 .docx 再解析", *result.get("warnings", [])]
    return result


def annotate_duplicates(db: Session, questions: list[dict]) -> dict:
    """Mark exact duplicates against bank + pending reviews + within-batch."""
    hashes = [item.get("content_hash") for item in questions if item.get("content_hash")]
    existing_map: dict[str, tuple[int, str]] = {}
    if hashes:
        rows = db.execute(
            select(Question.id, Question.question_code, Question.content_hash).where(
                Question.content_hash.in_(hashes),
                Question.deleted_at.is_(None),
            )
        ).all()
        for row in rows:
            if row.content_hash:
                existing_map[row.content_hash] = (row.id, row.question_code)

        # Fallback for legacy rows without content_hash: compare recomputed fingerprints lazily.
        missing = [item for item in questions if item.get("content_hash") and item["content_hash"] not in existing_map]
        if missing:
            legacy = db.scalars(
                select(Question).where(
                    Question.content_hash.is_(None),
                    Question.deleted_at.is_(None),
                ).limit(5000)
            ).all()
            for question in legacy:
                digest = content_fingerprint(
                    question_type=question.type,
                    title=question.title,
                    content=question.content,
                    answer=question.answer,
                )
                question.content_hash = digest
                existing_map.setdefault(digest, (question.id, question.question_code))

        pending = db.execute(
            select(QuestionImportReview.content_hash).where(
                QuestionImportReview.status == "PENDING",
                QuestionImportReview.content_hash.in_(hashes),
            )
        ).scalars().all()
        pending_set = set(pending)
    else:
        pending_set = set()

    seen_batch: dict[str, str] = {}
    duplicate_count = 0
    for item in questions:
        digest = item.get("content_hash")
        item["is_duplicate"] = False
        item["duplicate_of_id"] = None
        item["duplicate_of_code"] = None
        if not digest:
            continue
        if digest in existing_map:
            qid, code = existing_map[digest]
            item["is_duplicate"] = True
            item["duplicate_of_id"] = qid
            item["duplicate_of_code"] = code
            item["warnings"] = [
                *item.get("warnings", []),
                f"与题库题目 {code} 内容完全相同，确认导入后将进入审核队列",
            ]
            duplicate_count += 1
        elif digest in pending_set:
            item["is_duplicate"] = True
            item["warnings"] = [
                *item.get("warnings", []),
                "与待审核导入条目内容相同，确认导入后将进入审核队列",
            ]
            duplicate_count += 1
        elif digest in seen_batch:
            item["is_duplicate"] = True
            item["duplicate_of_code"] = seen_batch[digest]
            item["warnings"] = [
                *item.get("warnings", []),
                f"与本批次题目 {seen_batch[digest]} 内容相同，确认导入后将进入审核队列",
            ]
            duplicate_count += 1
        else:
            seen_batch[digest] = item.get("question_code") or digest[:8]
    return {
        "questions": questions,
        "duplicate_count": duplicate_count,
        "importable_count": len(questions) - duplicate_count,
    }


def _strip_import_meta(item: dict) -> dict:
    payload = dict(item)
    for key in (
        "warnings",
        "content_hash",
        "is_duplicate",
        "duplicate_of_id",
        "duplicate_of_code",
        "tag_names",
        "force_import",
        "on_duplicate",
    ):
        payload.pop(key, None)
    return payload


def _replace_question_links(
    db: Session,
    question_id: int,
    *,
    tag_ids: list[int],
    stage_ids: list[int],
    category_ids: list[int],
    programming: dict | None,
) -> None:
    from .question_models import QuestionCategory, QuestionStage

    db.execute(delete(QuestionTag).where(QuestionTag.question_id == question_id))
    db.execute(delete(QuestionStage).where(QuestionStage.question_id == question_id))
    db.execute(delete(QuestionCategory).where(QuestionCategory.question_id == question_id))
    existing_problem = db.scalar(
        select(ProgrammingProblem).where(ProgrammingProblem.question_id == question_id)
    )
    if existing_problem is not None:
        db.execute(
            delete(TestCase).where(TestCase.programming_problem_id == existing_problem.id)
        )
        db.delete(existing_problem)
        db.flush()
    if tag_ids:
        db.add_all(QuestionTag(question_id=question_id, tag_id=tag_id) for tag_id in tag_ids)
    if stage_ids:
        db.add_all(QuestionStage(question_id=question_id, stage_id=sid) for sid in stage_ids)
    if category_ids:
        db.add_all(
            QuestionCategory(question_id=question_id, category_id=cid) for cid in category_ids
        )
    if programming:
        problem = ProgrammingProblem(
            question_id=question_id,
            allowed_languages=programming["allowed_languages"],
            time_limit_ms=programming["time_limit_ms"],
            memory_limit_kb=programming["memory_limit_kb"],
        )
        db.add(problem)
        db.flush()
        db.add_all(
            TestCase(programming_problem_id=problem.id, **test_case)
            for test_case in programming["test_cases"]
        )


def persist_question(db: Session, item: dict, admin: User) -> Question:
    payload = _strip_import_meta(item)
    tag_ids = payload.pop("tag_ids", []) or []
    stage_ids = payload.pop("stage_ids", None) or []
    category_ids = payload.pop("category_ids", None) or []
    programming = payload.pop("programming", None)
    content_hash = content_fingerprint(
        question_type=payload["type"],
        title=payload["title"],
        content=payload["content"],
        answer=payload.get("answer"),
    )
    question = Question(**payload, content_hash=content_hash, created_by=admin.id)
    db.add(question)
    db.flush()
    _replace_question_links(
        db,
        question.id,
        tag_ids=tag_ids,
        stage_ids=stage_ids,
        category_ids=category_ids,
        programming=programming,
    )
    return question


def update_existing_question(
    db: Session,
    question_id: int,
    item: dict,
) -> Question:
    """Overwrite bank question content in place; keep id / question_code / snapshots."""
    question = db.get(Question, question_id)
    if question is None or question.deleted_at is not None:
        raise HTTPException(status_code=404, detail=f"重复原题不存在：{question_id}")
    payload = _strip_import_meta(item)
    tag_ids = payload.pop("tag_ids", []) or []
    stage_ids = payload.pop("stage_ids", None) or []
    category_ids = payload.pop("category_ids", None) or []
    programming = payload.pop("programming", None)
    # Never change identity fields — published exam snapshots stay valid.
    payload.pop("question_code", None)
    payload.pop("created_by", None)
    question.type = payload["type"]
    question.title = payload["title"]
    question.content = payload["content"]
    question.difficulty = payload["difficulty"]
    question.answer = payload.get("answer")
    question.explanation = payload.get("explanation")
    question.qa_rubrics = payload.get("qa_rubrics")
    question.content_hash = content_fingerprint(
        question_type=question.type,
        title=question.title,
        content=question.content,
        answer=question.answer,
    )
    db.flush()
    _replace_question_links(
        db,
        question.id,
        tag_ids=tag_ids,
        stage_ids=stage_ids,
        category_ids=category_ids,
        programming=programming if question.type == "PROGRAMMING" else None,
    )
    return question


def resolve_import_headers(headers: list[str]) -> list[str] | None:
    """Map Excel header row to internal keys. Accepts cascaded or legacy flat tag columns.

    Skips empty cells and the template's hidden helper column「联动键（勿改）」so the
    official downloadable workbook imports cleanly.
    """
    cleaned: list[str] = []
    for header in headers:
        text = (header or "").replace("\ufeff", "").strip()
        if not text or text in HELPER_HEADER_LABELS:
            continue
        cleaned.append(text)
    mapped = [HEADER_ALIASES.get(header) for header in cleaned]
    if any(item is None for item in mapped):
        return None
    if mapped in (HEADERS, LEGACY_HEADERS):
        return mapped
    return None


def resolve_type_sheet_headers(headers: list[str]) -> list[str] | None:
    """Map a per-type sheet header row. Requires 题号 + 题干 at minimum."""
    cleaned: list[str] = []
    for header in headers:
        text = (header or "").replace("\ufeff", "").strip()
        if not text or text in HELPER_HEADER_LABELS:
            continue
        cleaned.append(text)
    mapped: list[str] = []
    for header in cleaned:
        key = HEADER_ALIASES.get(header)
        if key is None:
            return None
        mapped.append(key)
    if "question_code" not in mapped or "content" not in mapped:
        return None
    return mapped


def _append_option_lines_to_stem(stem: str, option_lines: list[str]) -> str:
    if not option_lines:
        return stem
    text = stem.rstrip()
    first_key = option_lines[0].split(".", 1)[0]
    if re.search(rf"(?m)^\s*{re.escape(first_key)}\s*[.．、]", text):
        return text
    return f"{text}\n" + "\n".join(option_lines) if text else "\n".join(option_lines)


def _normalize_stem_image_path(value: str) -> str:
    text = str(value or "").strip().replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    if not text:
        return ""
    if text.lower().startswith("assets/"):
        return "assets/" + text.split("/", 1)[1]
    return f"assets/{text.lstrip('/')}"


_STEM_IMAGE_PLACEHOLDERS = frozenset({
    "（在此列插入图片）",
    "(在此列插入图片)",
    "在此列插入图片",
    "插入图片",
    "（插入图片）",
    "(插入图片)",
})
_DISPIMG_RE = re.compile(r'DISPIMG\s*\(\s*"([^"]+)"', re.IGNORECASE)


def _is_dispimg_or_formula_ref(value: str) -> bool:
    """True for WPS/Excel in-cell image formulas that must not become assets/ paths."""
    text = str(value or "").strip()
    if not text:
        return False
    if "DISPIMG" in text.upper():
        return True
    if text.startswith("="):
        return True
    return False


def parse_stem_image_refs(value: object) -> list[str]:
    """Turn 题干图片 cell into markdown image lines for ZIP assets/ paths.

    Ignores DISPIMG / formula cells (handled by extract_xlsx_embedded_images)
    and bare numeric placeholders that are not file paths.
    """
    text = str(value or "").strip()
    if not text or text in _STEM_IMAGE_PLACEHOLDERS:
        return []
    if _is_dispimg_or_formula_ref(text):
        return []
    refs: list[str] = []
    seen: set[str] = set()
    for part in re.split(r"[;；,\n|]+", text):
        item = part.strip().strip('"').strip("'")
        if not item or item in _STEM_IMAGE_PLACEHOLDERS:
            continue
        if _is_dispimg_or_formula_ref(item):
            continue
        if item.isdigit():
            continue
        if item.startswith("![") and "](" in item:
            ref = item
            marker = item
        else:
            path = _normalize_stem_image_path(item)
            if not path:
                continue
            ref = f"![题目图片]({path})"
            marker = path
        if marker in seen or any(marker in existing for existing in refs):
            continue
        seen.add(marker)
        refs.append(ref)
    return refs


_OPTION_LINE_START = re.compile(r"^\s*[A-Z]\s*[.．、)）]")


def _append_images_to_stem(stem: str, image_refs: list[str]) -> str:
    """Attach image markdown to the stem, before any A/B/C option block when present.

    Excel import often builds ``stem + options`` then injects pictures; putting
    images after options caused the admin editor / viewer to drop them when
    splitting stem vs options.
    """
    if not image_refs:
        return stem
    text = str(stem or "")
    to_add = [ref for ref in image_refs if ref not in text]
    if not to_add:
        return text.rstrip()
    lines = text.splitlines()
    insert_at = next((index for index, line in enumerate(lines) if _OPTION_LINE_START.match(line)), len(lines))
    merged = [*lines[:insert_at], *to_add, *lines[insert_at:]]
    return "\n".join(merged).strip()


def expand_type_sheet_raw(raw: dict, qtype: str) -> dict:
    """Normalize a typed-sheet row dict into keys understood by normalize_row."""
    content = str(raw.get("content") or "")
    content = _append_images_to_stem(content, parse_stem_image_refs(raw.get("stem_images")))
    option_lines: list[str] = []
    for letter, key in zip(OPTION_COLUMN_LETTERS, OPTION_COLUMN_KEYS, strict=True):
        text = str(raw.get(key) or "").strip()
        if text:
            option_lines.append(f"{letter}. {text}")
    content = _append_option_lines_to_stem(content, option_lines)

    answer = raw.get("answer")
    if qtype == "FILL_BLANK":
        blanks = [str(raw.get(key) or "").strip() for key in BLANK_COLUMN_KEYS]
        blanks = [item for item in blanks if item]
        if blanks:
            answer = "|".join(blanks) if len(blanks) > 1 else blanks[0]

    title = str(raw.get("title") or "").strip()
    if not title:
        title = content.strip().split("\n", 1)[0][:40] if content.strip() else ""

    return {
        "question_code": raw.get("question_code"),
        "type": qtype,
        "title": title,
        "content": content,
        "difficulty": raw.get("difficulty"),
        "answer": answer,
        "explanation": raw.get("explanation"),
        "tag_level1": raw.get("tag_level1"),
        "tag_level2": raw.get("tag_level2"),
        "prog_languages": raw.get("prog_languages"),
        "prog_time_ms": raw.get("prog_time_ms"),
        "prog_memory_kb": raw.get("prog_memory_kb"),
        "prog_sample_in": raw.get("prog_sample_in"),
        "prog_sample_out": raw.get("prog_sample_out"),
        "programming_json": raw.get("programming_json"),
        "tags": raw.get("tags"),
    }


def build_tag_tree(tags: list[Tag]) -> list[tuple[str, list[str]]]:
    """Return [(level1_name, [level2_name, ...]), ...] for active tags."""
    by_id = {tag.id: tag for tag in tags}
    children: dict[int | None, list[Tag]] = {}
    for tag in tags:
        children.setdefault(tag.parent_id, []).append(tag)
    roots = sorted(children.get(None, []), key=lambda item: (item.name, item.id))
    tree: list[tuple[str, list[str]]] = []
    for root in roots:
        kids = sorted(children.get(root.id, []), key=lambda item: (item.name, item.id))
        tree.append((root.name.strip(), [kid.name.strip() for kid in kids]))
    for tag in tags:
        if tag.parent_id is not None and tag.parent_id not in by_id:
            tree.append((tag.name.strip(), []))
    return tree


def _setup_tag_lookup_sheets(workbook: Workbook, tree: list[tuple[str, list[str]]]) -> bool:
    """Create hidden 标签映射 / 标签数据 sheets and defined names. Returns True if tags exist."""
    map_sheet = workbook.create_sheet("标签映射")
    map_sheet.append(["一级标签", "联动键"])
    data_sheet = workbook.create_sheet("标签数据")
    data_sheet.append(["一级标签列表"])

    for index, (level1, children) in enumerate(tree):
        key = f"TagL1_{index}"
        map_sheet.append([level1, key])
        data_sheet.cell(row=index + 2, column=1, value=level1)
        col = index + 2
        data_sheet.cell(row=1, column=col, value=key)
        data_sheet.cell(row=2, column=col, value="")  # empty = 仅用一级 / 回退
        for child_index, child in enumerate(children, start=3):
            data_sheet.cell(row=child_index, column=col, value=child)
        end_row = max(2, len(children) + 2)
        col_letter = get_column_letter(col)
        workbook.defined_names.add(
            DefinedName(
                name=key,
                attr_text=f"'标签数据'!${col_letter}$2:${col_letter}${end_row}",
            )
        )

    if tree:
        last_l1 = len(tree) + 1
        workbook.defined_names.add(
            DefinedName(name="TagLevel1List", attr_text=f"'标签数据'!$A$2:$A${last_l1}")
        )
    else:
        data_sheet.cell(row=2, column=1, value="（暂无可用标签，请先在系统中创建）")

    map_sheet.column_dimensions["A"].width = 24
    map_sheet.column_dimensions["B"].width = 14
    data_sheet.column_dimensions["A"].width = 24
    map_sheet.sheet_state = "hidden"
    data_sheet.sheet_state = "hidden"
    return bool(tree)


def _apply_sheet_column_widths(sheet, widths: list[int]) -> None:
    for index, width in enumerate(widths, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = width


def _add_difficulty_validation(sheet, cell_range: str) -> None:
    difficulty_dv = DataValidation(
        type="list",
        formula1='"' + ",".join(DIFFICULTY_CHOICES_ZH) + '"',
        allow_blank=False,
        showErrorMessage=True,
        errorTitle="难度",
        error="请从下拉列表选择难度",
    )
    difficulty_dv.add(cell_range)
    sheet.add_data_validation(difficulty_dv)


def _add_tag_cascade_validation(
    sheet,
    *,
    l1_col: str,
    l2_col: str,
    helper_col: str,
    helper_col_index: int,
    l1_formula_col: str,
    has_tags: bool,
) -> None:
    """Attach 一级/二级 dropdowns and a hidden helper column for INDIRECT cascade."""
    sheet.column_dimensions[helper_col].hidden = True
    sheet[f"{helper_col}1"] = "联动键（勿改）"
    for row in range(2, 2002):
        sheet.cell(
            row=row,
            column=helper_col_index,
            value=f'=IFERROR(VLOOKUP({l1_formula_col}{row},标签映射!$A:$B,2,FALSE),"")',
        )
    if not has_tags:
        return
    l1_dv = DataValidation(
        type="list",
        formula1="=TagLevel1List",
        allow_blank=True,
        showErrorMessage=True,
        errorTitle="一级标签",
        error="请从下拉选择一级标签；清空可取消标签",
        showInputMessage=True,
        promptTitle="一级标签",
        prompt="先选一级；改选一级前建议清空二级（回退）",
    )
    l1_dv.add(f"{l1_col}2:{l1_col}2001")
    sheet.add_data_validation(l1_dv)

    l2_dv = DataValidation(
        type="list",
        formula1=f"=INDIRECT({helper_col}2)",
        allow_blank=True,
        showErrorMessage=False,
        showInputMessage=True,
        promptTitle="二级标签",
        prompt="再选二级；留空则只用一级（回退）。更换一级前请先清空本列",
    )
    l2_dv.add(f"{l2_col}2:{l2_col}2001")
    sheet.add_data_validation(l2_dv)


def template_file(
    tag_paths: list[str] | None = None,
    tag_tree: list[tuple[str, list[str]]] | None = None,
) -> BytesIO:
    """Build per-type Chinese Excel template with cascaded tag dropdowns."""
    workbook = Workbook()
    tree = tag_tree or []
    sample_l1 = tree[0][0] if tree else ""
    sample_l2 = tree[0][1][0] if tree and tree[0][1] else ""
    sample_l1_b = tree[1][0] if len(tree) > 1 else sample_l1
    sample_l2_b = tree[1][1][0] if len(tree) > 1 and tree[1][1] else ""

    guide = workbook.active
    guide.title = "填写说明"
    for line in [
        "Excel 题目导入说明（按题型分表填写）",
        "1. 每种题型一张表：单选题 / 多选题 / 判断题 / 填空题 / 编程题 / 问答题；只填需要的表即可。",
        "2. 选择题把选项写在「选项A～F」列，题干只写题面；正确答案：单选填 A，多选填 A,C。",
        "3. 判断题正确答案填「正确」或「错误」；填空题把各空答案写入「空1～空4答案」。",
        "4. 编程题在本表填语言/时限/样例；更多公开/隐藏用例请写「编程用例」表（按题号关联）。提交后自动评测，请写完整可运行程序。",
        "5. 问答题在本表填参考答案；多评分点请写「问答评分」表（按题号关联）。",
        "6. 「题干图片」列：推荐在单元格内插入图片（WPS「图片→单元格内」或 Excel「插入→图片→放置在单元格中」）；也支持浮动图片。",
        "7. 导入时系统自动提取单元格内图片（DISPIMG）与浮动图片并写入题库；直接上传 .xlsx 即可，不必再打 ZIP。",
        "8. 兼容备选：也可填 assets/xxx.png 路径后打 ZIP（questions.xlsx + assets/）。",
        "9. 标签请用表内「一级标签 / 二级标签」下拉选择（来自当前组织标签树）；难度也为下拉，请勿改动表头。",
        "10. 导入确认页仍可用选择框调整标签；学习阶段 / 考试分类请入库后在题目编辑页补充（用于刷题筛选）。",
        "11. 重复题可选：送审 / 更新原题 / 强制新建 / 跳过。软删题目不可再被新卷/新练习引用。",
        "12. 仍兼容旧版「题目」单表模板。",
    ]:
        guide.append([line])
    guide.column_dimensions["A"].width = 108

    has_tags = _setup_tag_lookup_sheets(workbook, tree)

    # --- 单选题 ---
    # A题号 B标题 C题干 D题干图片 E难度 F-K选项 L正确答案 M解析 N一级 O二级 P联动
    single = workbook.create_sheet("单选题")
    single.append(CHOICE_SHEET_HEADERS_ZH)
    single.append([
        "SC-001",
        "示例单选题",
        "观察示意图，下列说法正确的是（  ）。",
        "（在此列插入图片）",
        "简单",
        "选项一",
        "选项二",
        "选项三",
        "选项四",
        "",
        "",
        "A",
        "解析说明",
        sample_l1,
        sample_l2,
    ])
    single.freeze_panes = "A2"
    single.auto_filter.ref = "A1:O2"
    _apply_sheet_column_widths(single, [12, 18, 36, 28, 8, 14, 14, 14, 14, 12, 12, 10, 16, 14, 14])
    single.row_dimensions[2].height = 72
    _add_difficulty_validation(single, "E2:E2001")
    _add_tag_cascade_validation(
        single, l1_col="N", l2_col="O", helper_col="P", helper_col_index=16, l1_formula_col="N", has_tags=has_tags
    )

    # --- 多选题 ---
    multi = workbook.create_sheet("多选题")
    multi.append(CHOICE_SHEET_HEADERS_ZH)
    multi.append([
        "MC-001",
        "示例多选题",
        "下列正确的有（  ）。",
        "",
        "中等",
        "说法一",
        "说法二",
        "说法三",
        "说法四",
        "",
        "",
        "A,C",
        "多选解析",
        sample_l1,
        sample_l2,
    ])
    multi.freeze_panes = "A2"
    multi.auto_filter.ref = "A1:O2"
    _apply_sheet_column_widths(multi, [12, 18, 36, 22, 8, 14, 14, 14, 14, 12, 12, 10, 16, 14, 14])
    _add_difficulty_validation(multi, "E2:E2001")
    _add_tag_cascade_validation(
        multi, l1_col="N", l2_col="O", helper_col="P", helper_col_index=16, l1_formula_col="N", has_tags=has_tags
    )

    # --- 判断题 ---
    # A题号 B标题 C题干 D题干图片 E难度 F正确答案 G解析 H一级 I二级 J联动
    judge = workbook.create_sheet("判断题")
    judge.append(TRUE_FALSE_SHEET_HEADERS_ZH)
    judge.append([
        "TF-001",
        "示例判断题",
        "int 是 C 语言的基本整型。",
        "",
        "简单",
        "正确",
        "判断解析",
        sample_l1,
        sample_l2,
    ])
    judge.freeze_panes = "A2"
    judge.auto_filter.ref = "A1:I2"
    _apply_sheet_column_widths(judge, [12, 18, 40, 22, 8, 10, 16, 14, 14])
    _add_difficulty_validation(judge, "E2:E2001")
    tf_answer_dv = DataValidation(
        type="list",
        formula1='"正确,错误"',
        allow_blank=False,
        showErrorMessage=True,
        errorTitle="正确答案",
        error="请选择「正确」或「错误」",
    )
    tf_answer_dv.add("F2:F2001")
    judge.add_data_validation(tf_answer_dv)
    _add_tag_cascade_validation(
        judge, l1_col="H", l2_col="I", helper_col="J", helper_col_index=10, l1_formula_col="H", has_tags=has_tags
    )

    # --- 填空题 ---
    # A题号 B标题 C题干 D题干图片 E难度 F-I空1-4 J解析 K一级 L二级 M联动
    fill = workbook.create_sheet("填空题")
    fill.append(FILL_SHEET_HEADERS_ZH)
    fill.append([
        "FB-001",
        "示例填空题",
        "C 语言整型关键字是 ____，浮点型常用 ____。",
        "",
        "简单",
        "int",
        "float",
        "",
        "",
        "填空解析",
        sample_l1,
        sample_l2,
    ])
    fill.freeze_panes = "A2"
    fill.auto_filter.ref = "A1:L2"
    _apply_sheet_column_widths(fill, [12, 18, 40, 22, 8, 12, 12, 12, 12, 16, 14, 14])
    _add_difficulty_validation(fill, "E2:E2001")
    _add_tag_cascade_validation(
        fill, l1_col="K", l2_col="L", helper_col="M", helper_col_index=13, l1_formula_col="K", has_tags=has_tags
    )

    # --- 编程题 ---
    # A题号 B标题 C题干 D题干图片 E难度 F语言 G时间 H内存 I样例入 J样例出 K解析 L一级 M二级 N联动
    prog = workbook.create_sheet("编程题")
    prog.append(PROGRAMMING_SHEET_HEADERS_ZH)
    prog.append([
        "PG-001",
        "示例编程题",
        "请实现两数之和。",
        "",
        "中等",
        "C语言",
        "2000",
        "131072",
        "1 2",
        "3",
        "",
        sample_l1_b,
        sample_l2_b,
    ])
    prog.freeze_panes = "A2"
    prog.auto_filter.ref = "A1:M2"
    _apply_sheet_column_widths(prog, [12, 18, 36, 22, 8, 16, 12, 12, 16, 16, 14, 14, 14])
    _add_difficulty_validation(prog, "E2:E2001")
    lang_dv = DataValidation(
        type="list",
        formula1='"' + ",".join(PROG_LANGUAGE_CHOICES_ZH) + '"',
        allow_blank=True,
        showErrorMessage=True,
        errorTitle="允许语言",
        error="请从下拉选择允许语言（默认 C语言）",
        showInputMessage=True,
        promptTitle="允许语言",
        prompt="默认 C语言，可选 C++ / Python 3",
    )
    lang_dv.add("F2:F2001")
    prog.add_data_validation(lang_dv)
    time_dv = DataValidation(
        type="list",
        formula1='"' + ",".join(PROG_TIME_CHOICES) + '"',
        allow_blank=True,
        showInputMessage=True,
        promptTitle="时间限制",
        prompt="单位：毫秒；建议 2000",
    )
    time_dv.add("G2:G2001")
    prog.add_data_validation(time_dv)
    mem_dv = DataValidation(
        type="list",
        formula1='"' + ",".join(PROG_MEMORY_CHOICES) + '"',
        allow_blank=True,
        showInputMessage=True,
        promptTitle="内存限制",
        prompt="单位：KB；建议 131072",
    )
    mem_dv.add("H2:H2001")
    prog.add_data_validation(mem_dv)
    _add_tag_cascade_validation(
        prog, l1_col="L", l2_col="M", helper_col="N", helper_col_index=14, l1_formula_col="L", has_tags=has_tags
    )

    # --- 问答题 ---
    short = workbook.create_sheet("问答题")
    short.append(SHORT_ANSWER_SHEET_HEADERS_ZH)
    short.append([
        "SA-001",
        "示例问答题",
        "简述栈与队列的区别。",
        "",
        "中等",
        "栈后进先出，队列先进先出。",
        "问答解析",
        sample_l1,
        sample_l2,
    ])
    short.freeze_panes = "A2"
    short.auto_filter.ref = "A1:I2"
    _apply_sheet_column_widths(short, [12, 18, 40, 22, 8, 28, 16, 14, 14])
    _add_difficulty_validation(short, "E2:E2001")
    _add_tag_cascade_validation(
        short, l1_col="H", l2_col="I", helper_col="J", helper_col_index=10, l1_formula_col="H", has_tags=has_tags
    )

    # 配图说明（只读）
    pack = workbook.create_sheet("配图说明")
    for line in [
        "推荐：在各题型表的「题干图片」列插入「单元格内图片」",
        "1. 选中该行「题干图片」单元格",
        "2. WPS：插入 → 图片 → 单元格内（或图片工具里的「嵌入单元格」）",
        "   Excel：插入 → 图片 → 放置在单元格中",
        "3. 同一单元格可插入多张；保存 .xlsx 后直接上传",
        "4. 系统读取 DISPIMG / cellimages 按行提取图片并写入题库",
        "",
        "也支持：浮动图片（插入 → 图片 → 浮于文字上方 / 此工作表）",
        "",
        "备选（路径 + ZIP，适合批量素材库）",
        "question_import.zip",
        "├── questions.xlsx",
        "└── assets/",
        "    └── sc-001.png   ← 「题干图片」列填 assets/sc-001.png",
        "支持格式：.png / .jpg / .jpeg / .gif / .webp",
    ]:
        pack.append([line])
    pack.column_dimensions["A"].width = 88

    cases_sheet = workbook.create_sheet("编程用例")
    cases_sheet.append(CASE_HEADERS_ZH)
    cases_sheet.append(["PG-001", "1 2", "3", 10, "否"])
    cases_sheet.append(["PG-001", "4 5", "9", 10, "是"])
    _apply_sheet_column_widths(cases_sheet, [14, 24, 24, 10, 10])
    cases_sheet.freeze_panes = "A2"

    rubric_sheet = workbook.create_sheet("问答评分")
    rubric_sheet.append(RUBRIC_HEADERS_ZH)
    rubric_sheet.append(["SA-001", "正确对比结构", 5, "提到 LIFO/FIFO"])
    rubric_sheet.append(["SA-001", "举例说明", 5, "各举一例"])
    _apply_sheet_column_widths(rubric_sheet, [14, 24, 8, 36])
    rubric_sheet.freeze_panes = "A2"

    ref = workbook.create_sheet("可选标签")
    ref.append(["一级标签", "二级标签", "完整路径"])
    if not tree:
        ref.append(["（无）", "", ""])
    for level1, children in tree:
        if not children:
            ref.append([level1, "（无二级，可只选一级）", level1])
        for child in children:
            ref.append([level1, child, f"{level1} / {child}"])
    for col, width in zip("ABC", (18, 24, 36), strict=True):
        ref.column_dimensions[col].width = width
    ref.freeze_panes = "A2"

    if tag_paths:
        legacy = workbook.create_sheet("全部路径")
        legacy.append(["完整路径（备用；一般请用一级+二级下拉）"])
        for path in tag_paths:
            legacy.append([path])
        legacy.column_dimensions["A"].width = 48
        legacy.sheet_state = "hidden"

    workbook.active = guide
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output


@router.get("/template")
def download_question_template(
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    tags = db.scalars(
        select(Tag).where(Tag.is_active.is_(True)).order_by(Tag.full_path.asc(), Tag.id.asc())
    ).all()
    tree = build_tag_tree(list(tags))
    paths = [normalize_tag_path(tag.full_path or tag.name) for tag in tags]
    filename = "题目导入模板.xlsx"
    return StreamingResponse(
        template_file(tag_paths=paths, tag_tree=tree),
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"question-import-template.xlsx\"; "
                f"filename*=UTF-8''{quote(filename)}"
            ),
        },
    )


def parse_answer(value, question_type: str):
    if question_type == "MULTIPLE_CHOICE":
        return [item.strip() for item in str(value or "").split(",") if item.strip()]
    if question_type == "TRUE_FALSE":
        raw = str(value).strip().lower()
        if raw in {"true", "是", "正确", "1"}:
            return True
        if raw in {"false", "否", "错误", "0"}:
            return False
        return value
    if question_type == "FILL_BLANK":
        raw = str(value or "").strip()
        return [item.strip() for item in raw.split("|") if item.strip()] if "|" in raw else raw
    if question_type == "PROGRAMMING":
        return None
    return str(value or "").strip()


def _tag_names_from_row(raw: dict) -> list[str]:
    """Build tag refs from cascaded columns or legacy flat tags cell."""
    level1 = str(raw.get("tag_level1") or "").strip()
    level2 = str(raw.get("tag_level2") or "").strip()
    if level1 or level2:
        if level1 and level2:
            return [normalize_tag_path(f"{level1}/{level2}")]
        if level1:
            return [level1]  # 回退：仅一级
        return []
    tag_raw = str(raw.get("tags") or "")
    return [
        tag.strip()
        for tag in re.split(r"[;；]", tag_raw)
        if tag.strip() and "请从下拉选择" not in tag and "可选标签" not in tag
    ]


def _parse_prog_languages(value: object) -> list[str]:
    text = str(value or "").strip()
    if not text:
        return []
    languages: list[str] = []
    seen: set[str] = set()
    for part in re.split(r"[;；,，/|]", text):
        key = PROG_LANGUAGE_ALIASES.get(part.strip().lower())
        if key and key not in seen:
            seen.add(key)
            languages.append(key)
    return languages


def _build_programming_from_row(raw: dict, row_number: int) -> tuple[dict | None, str | None]:
    """Prefer spreadsheet columns; fall back to legacy programming_json."""
    languages = _parse_prog_languages(raw.get("prog_languages"))
    has_structured = any(
        str(raw.get(key) or "").strip()
        for key in ("prog_languages", "prog_time_ms", "prog_memory_kb", "prog_sample_in", "prog_sample_out")
    )
    programming_raw = raw.get("programming_json")
    if programming_raw and str(programming_raw).strip() and not has_structured:
        try:
            return json.loads(str(programming_raw)), None
        except (TypeError, ValueError):
            return None, f"第 {row_number} 行编程配置不是有效 JSON"

    if not languages:
        languages = list(DEFAULT_PROG_LANGUAGES)

    try:
        time_limit_ms = int(str(raw.get("prog_time_ms") or "2000").strip() or "2000")
        memory_limit_kb = int(str(raw.get("prog_memory_kb") or "131072").strip() or "131072")
    except ValueError:
        return None, f"第 {row_number} 行时间/内存限制必须是整数"

    if not (1 <= time_limit_ms <= 120000):
        return None, f"第 {row_number} 行时间限制需在 1～120000 毫秒"
    if not (1024 <= memory_limit_kb <= 1048576):
        return None, f"第 {row_number} 行内存限制需在 1024～1048576 KB"

    sample_in = str(raw.get("prog_sample_in") or "")
    sample_out = str(raw.get("prog_sample_out") or "")
    test_cases: list[dict] = []
    if sample_in.strip() or sample_out.strip():
        test_cases.append(
            {
                "input_data": sample_in,
                "expected_output": sample_out,
                "is_public": True,
                "score": 1,
            }
        )

    return {
        "allowed_languages": languages,
        "time_limit_ms": time_limit_ms,
        "memory_limit_kb": memory_limit_kb,
        "test_cases": test_cases,
    }, None


def normalize_row(
    values: list,
    row_number: int,
    *,
    header_keys: list[str] | None = None,
    validate: bool = True,
    defer_answer: bool = False,
) -> tuple[dict | None, str | None]:
    keys = header_keys or HEADERS
    raw = dict(zip(keys, values, strict=False))
    if not any(value is not None and str(value).strip() for value in values):
        return None, None
    type_raw = str(raw.get("type") or "").strip()
    qtype = TYPE_ALIASES.get(type_raw) or TYPE_ALIASES.get(type_raw.lower()) or TYPE_ALIASES.get(type_raw.upper())
    if not qtype:
        return None, f"第 {row_number} 行题型无法识别：{type_raw or '（空）'}（可用：{' / '.join(TYPE_CHOICES_ZH)}）"
    # Design sheets may use stem without title.
    if (raw.get("title") is None or not str(raw.get("title")).strip()) and raw.get("content") is not None:
        stem = str(raw.get("content") or "").strip()
        if stem:
            raw["title"] = stem[:40]
    required_keys = ["question_code", "type", "title", "content", "difficulty"]
    answer_deferred_types = {"SINGLE_CHOICE", "MULTIPLE_CHOICE", "FILL_BLANK", "TRUE_FALSE", "SHORT_ANSWER"}
    if qtype != "PROGRAMMING" and not (defer_answer and qtype in answer_deferred_types):
        required_keys.append("answer")
    missing = [key for key in required_keys if raw.get(key) is None or not str(raw[key]).strip()]
    if missing:
        label_map = {**dict(zip(HEADERS, CHINESE_HEADERS, strict=True)), **dict(zip(LEGACY_HEADERS, LEGACY_CHINESE_HEADERS, strict=True))}
        missing_zh = [label_map.get(key, key) for key in missing]
        return None, f"第 {row_number} 行缺少必填列：{', '.join(missing_zh)}"
    difficulty_raw = str(raw.get("difficulty") or "").strip()
    difficulty = (
        DIFFICULTY_ALIASES.get(difficulty_raw)
        or DIFFICULTY_ALIASES.get(difficulty_raw.lower())
        or DIFFICULTY_ALIASES.get(difficulty_raw.upper())
    )
    if not difficulty:
        return None, (
            f"第 {row_number} 行难度无法识别：{difficulty_raw or '（空）'}"
            f"（可用：{' / '.join(DIFFICULTY_CHOICES_ZH)}）"
        )
    answer_raw = raw.get("answer")
    if defer_answer and (answer_raw is None or not str(answer_raw).strip()):
        answer = None if qtype != "TRUE_FALSE" else None
    else:
        answer = parse_answer(answer_raw, qtype)
    programming = None
    has_prog_fields = any(
        str(raw.get(key) or "").strip()
        for key in (
            "prog_languages",
            "prog_time_ms",
            "prog_memory_kb",
            "prog_sample_in",
            "prog_sample_out",
            "programming_json",
        )
    )
    if qtype == "PROGRAMMING":
        programming, prog_error = _build_programming_from_row(raw, row_number)
        if prog_error:
            return None, prog_error
    elif has_prog_fields:
        return None, f"第 {row_number} 行非编程题不能填写编程相关列"
    tag_names = _tag_names_from_row(raw)
    payload = {
        "question_code": str(raw["question_code"]).strip(),
        "type": qtype,
        "title": str(raw["title"]).strip(),
        "content": str(raw["content"]),
        "difficulty": difficulty,
        "answer": answer,
        "explanation": str(raw.get("explanation") or "").strip() or None,
        "tag_names": tag_names,
        "programming": programming,
        "qa_rubrics": None,
    }
    if not validate:
        return payload, None
    try:
        validated = QuestionIn.model_validate({key: value for key, value in payload.items() if key != "tag_names"})
    except ValidationError as exc:
        message = "; ".join(f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}" for error in exc.errors())
        return None, f"第 {row_number} 行校验失败：{message}"
    result = {**validated.model_dump(), "tag_names": payload["tag_names"]}
    score_raw = raw.get("score")
    if score_raw is not None and str(score_raw).strip() != "":
        try:
            result["score"] = max(1, int(float(str(score_raw).strip())))
        except ValueError:
            return None, f"第 {row_number} 行分值无效：{score_raw}"
    return result, None


class DocxTestCaseIn(BaseModel):
    input_data: str = Field(max_length=100000)
    expected_output: str = Field(max_length=100000)
    is_public: bool = False
    score: int = Field(ge=0, le=100000)


class DocxProgrammingIn(BaseModel):
    allowed_languages: list[str] = Field(min_length=1, max_length=20)
    time_limit_ms: int = Field(default=2000, ge=1, le=120000)
    memory_limit_kb: int = Field(default=131072, ge=1024, le=1048576)
    test_cases: list[DocxTestCaseIn] = Field(min_length=1, max_length=200)


class DocxQaRubricIn(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    points: int = Field(ge=0, le=100000)
    description: str | None = Field(default=None, max_length=2000)


class DocxQuestionIn(BaseModel):
    model_config = ConfigDict(extra="ignore")
    question_code: str = Field(min_length=1, max_length=40)
    type: str
    title: str = Field(min_length=1, max_length=255)
    content: str = Field(min_length=1)
    difficulty: str
    answer: object = None
    explanation: str | None = None
    tag_ids: list[int] = Field(default_factory=list, max_length=50)
    programming: DocxProgrammingIn | None = None
    qa_rubrics: list[DocxQaRubricIn] | None = None
    content_hash: str | None = None
    is_duplicate: bool = False
    duplicate_of_id: int | None = None
    duplicate_of_code: str | None = None
    force_import: bool = False
    # review | force_new | update | skip  (force_import=True still means force_new)
    on_duplicate: str | None = Field(default=None, max_length=20)


class DocxCommitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    source_name: str | None = Field(default=None, max_length=255)
    batch_id: int | None = Field(default=None, ge=1)
    questions: list[DocxQuestionIn] = Field(min_length=1, max_length=MAX_ROWS)


class ReviewDecisionIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: str | None = Field(default=None, max_length=2000)


def _preview_document(content: bytes, filename: str, db: Session, admin: User) -> dict:
    suffix = Path(filename).suffix.lower()
    if suffix in DOCX_EXTENSIONS:
        try:
            with ZipFile(BytesIO(content)) as archive:
                if "word/document.xml" not in archive.namelist():
                    raise HTTPException(status_code=422, detail="文件不是有效的 .docx 文档")
        except BadZipFile as exc:
            raise HTTPException(status_code=422, detail="文件不是有效的 .docx 文档") from exc
        result = parse_docx(content, db=db, admin=admin)
    elif suffix in TEXT_EXTENSIONS:
        result = parse_txt(content)
    elif suffix in PDF_EXTENSIONS:
        result = parse_pdf(content)
    elif suffix in DOC_EXTENSIONS:
        result = parse_doc(content, db=db, admin=admin)
    else:
        raise HTTPException(
            status_code=422,
            detail="请上传 .docx / .doc / .pdf / .txt 文档（Excel 请使用 /questions/import/excel/preview）",
        )
    annotated = annotate_duplicates(db, result["questions"])
    kind = Path(filename).suffix.lower().lstrip(".") or "docx"
    if kind not in {"docx", "doc", "pdf", "txt", "md"}:
        kind = "docx"
    batch = _create_import_batch(
        db,
        admin=admin,
        source_name=filename,
        source_kind=kind,
        valid_count=len(annotated["questions"]),
        error_count=0,
        duplicate_count=annotated["duplicate_count"],
        errors=[],
    )
    db.commit()  # persist any extracted images / backfilled hashes / batch
    return {
        "questions": annotated["questions"],
        "warnings": result.get("warnings", []),
        "count": len(annotated["questions"]),
        "duplicate_count": annotated["duplicate_count"],
        "importable_count": annotated["importable_count"],
        "source_name": filename,
        "batch_id": batch.id,
    }


@router.post("/docx/preview")
async def preview_docx(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Backward-compatible Word preview endpoint (also accepts txt/pdf/doc)."""
    if not file.filename:
        raise HTTPException(status_code=422, detail="请上传文档文件")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="文件不能超过 10 MB")
    return _preview_document(content, file.filename, db, admin)


@router.post("/preview")
async def preview_document(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    if not file.filename:
        raise HTTPException(status_code=422, detail="请上传文档文件")
    suffix = Path(file.filename).suffix.lower()
    if suffix not in PREVIEW_EXTENSIONS:
        raise HTTPException(status_code=422, detail="请上传 .docx / .doc / .pdf / .txt 文档")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="文件不能超过 10 MB")
    return _preview_document(content, file.filename, db, admin)


def _create_import_batch(
    db: Session,
    *,
    admin: User,
    source_name: str,
    source_kind: str,
    valid_count: int,
    error_count: int,
    duplicate_count: int,
    errors: list[str],
) -> QuestionImportBatch:
    batch = QuestionImportBatch(
        org_id=admin.org_id,
        created_by=admin.id,
        source_name=(source_name or "import")[:255],
        source_kind=source_kind,
        status="PENDING_CONFIRM",
        total_count=valid_count + error_count,
        valid_count=valid_count,
        error_count=error_count,
        duplicate_count=duplicate_count,
        created_count=0,
        queued_count=0,
        errors=list(errors),
        created_at=datetime.now(timezone.utc),
    )
    db.add(batch)
    db.flush()
    return batch


def _get_batch_for_admin(db: Session, batch_id: int, admin: User) -> QuestionImportBatch:
    batch = db.get(QuestionImportBatch, batch_id)
    if batch is None or batch.org_id != admin.org_id:
        raise HTTPException(status_code=404, detail="导入批次不存在")
    return batch


def _serialize_batch(row: QuestionImportBatch) -> dict:
    return {
        "id": row.id,
        "source_name": row.source_name,
        "source_kind": row.source_kind,
        "status": row.status,
        "total_count": row.total_count,
        "valid_count": row.valid_count,
        "error_count": row.error_count,
        "duplicate_count": row.duplicate_count,
        "created_count": row.created_count,
        "queued_count": row.queued_count,
        "created_by": row.created_by,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "confirmed_at": row.confirmed_at.isoformat() if row.confirmed_at else None,
        "finished_at": row.finished_at.isoformat() if row.finished_at else None,
    }


@router.post("/docx/commit")
def commit_docx_questions(
    payload: DocxCommitIn,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    batch: QuestionImportBatch | None = None
    if payload.batch_id is not None:
        batch = _get_batch_for_admin(db, payload.batch_id, admin)
        if batch.status not in {"PENDING_CONFIRM", "FAILED"}:
            raise HTTPException(status_code=409, detail="该导入批次已结束，无法再次确认")

    parsed: list[dict] = []
    review_items: list[dict] = []
    update_items: list[dict] = []
    skipped = 0
    errors: list[str] = []
    seen_codes: set[str] = set()
    codes = [item.question_code for item in payload.questions]
    existing = set(db.scalars(select(Question.question_code).where(Question.question_code.in_(codes))).all()) if codes else set()

    # Re-check duplicates against current bank.
    hash_list = []
    for item in payload.questions:
        digest = item.content_hash or content_fingerprint(
            question_type=item.type,
            title=item.title,
            content=item.content,
            answer=item.answer,
        )
        hash_list.append(digest)
    existing_by_hash = {
        row.content_hash: (row.id, row.question_code)
        for row in db.execute(
            select(Question.id, Question.question_code, Question.content_hash).where(
                Question.content_hash.in_(hash_list),
                Question.deleted_at.is_(None),
            )
        ).all()
        if row.content_hash
    }
    batch_seen: dict[str, str] = {}

    for index, item in enumerate(payload.questions, start=1):
        item_payload = item.model_dump()
        digest = hash_list[index - 1]
        item_payload["content_hash"] = digest
        strategy = (item.on_duplicate or "").strip().lower() or None
        if item.force_import and not strategy:
            strategy = "force_new"
        if strategy not in {None, "review", "force_new", "update", "skip"}:
            errors.append(f"第 {index} 题 on_duplicate 无效：{item.on_duplicate}")
            continue

        if item.question_code in seen_codes:
            errors.append(f"第 {index} 题题号重复：{item.question_code}")
        seen_codes.add(item.question_code)
        # Updating an existing bank row keeps its code; skip code-collision check.
        if strategy != "update" and item.question_code in existing:
            errors.append(f"第 {index} 题题号已存在：{item.question_code}")
        if not item.title.strip() or item.title.strip() == TITLE_PLACEHOLDER:
            errors.append(f"第 {index} 题（{item.question_code}）尚未填写标题，请补充后再入库")
            continue
        try:
            validated = QuestionIn.model_validate(
                {key: value for key, value in item_payload.items() if key in {
                    "question_code", "type", "title", "content", "difficulty",
                    "answer", "explanation", "tag_ids", "programming", "qa_rubrics",
                }}
            )
            clean = validated.model_dump()
            clean["content_hash"] = digest
        except ValidationError as exc:
            message = "; ".join(f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}" for error in exc.errors())
            errors.append(f"第 {index} 题校验失败：{message}")
            continue
        try:
            require_tags(db, item.tag_ids)
        except HTTPException as exc:
            errors.append(f"第 {index} 题标签无效：{exc.detail}")
            continue

        is_dup = False
        dup_id = item.duplicate_of_id
        if strategy != "force_new":
            if digest in existing_by_hash:
                is_dup = True
                dup_id = existing_by_hash[digest][0]
            elif digest in batch_seen:
                is_dup = True
            elif not strategy:
                batch_seen[digest] = item.question_code

        if strategy == "skip" and (is_dup or item.is_duplicate):
            skipped += 1
            continue

        if strategy == "update":
            target_id = dup_id or item.duplicate_of_id
            if not target_id:
                errors.append(f"第 {index} 题选择更新原题但未匹配到原题 ID")
                continue
            update_items.append({"question_id": target_id, "payload": clean})
            continue

        if is_dup and strategy != "force_new":
            review_items.append({
                "payload": clean,
                "content_hash": digest,
                "duplicate_of_id": dup_id or item.duplicate_of_id,
            })
        else:
            batch_seen[digest] = item.question_code
            parsed.append(clean)

    if errors:
        if batch is not None:
            batch.status = "FAILED"
            batch.errors = list(errors)[:500]
            batch.error_count = len(errors)
            batch.finished_at = datetime.now(timezone.utc)
            db.commit()
        raise HTTPException(status_code=422, detail={"message": "导入校验失败，未写入任何数据", "errors": errors})

    created = 0
    updated = 0
    queued = 0
    try:
        for item in parsed:
            persist_question(db, item, admin)
            created += 1
        for upd in update_items:
            update_existing_question(db, upd["question_id"], upd["payload"])
            updated += 1
        for review in review_items:
            db.add(
                QuestionImportReview(
                    status="PENDING",
                    source_name=payload.source_name,
                    batch_id=batch.id if batch else None,
                    content_hash=review["content_hash"],
                    duplicate_of_id=review["duplicate_of_id"],
                    payload=review["payload"],
                    created_by=admin.id,
                    created_at=datetime.now(timezone.utc),
                )
            )
            queued += 1
        if batch is not None:
            now = datetime.now(timezone.utc)
            batch.status = "COMPLETED"
            batch.created_count = created + updated
            batch.queued_count = queued
            batch.confirmed_at = now
            batch.finished_at = now
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="题号冲突，整批导入已取消") from exc
    except Exception:
        db.rollback()
        raise
    return {
        "created": created,
        "updated": updated,
        "skipped": skipped,
        "queued_for_review": queued,
        "errors": [],
        "batch_id": batch.id if batch else None,
    }


def _serialize_review(row: QuestionImportReview) -> dict:
    return {
        "id": row.id,
        "status": row.status,
        "source_name": row.source_name,
        "batch_id": row.batch_id,
        "content_hash": row.content_hash,
        "duplicate_of_id": row.duplicate_of_id,
        "payload": row.payload,
        "created_by": row.created_by,
        "reviewed_by": row.reviewed_by,
        "created_question_id": row.created_question_id,
        "review_note": row.review_note,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "reviewed_at": row.reviewed_at.isoformat() if row.reviewed_at else None,
    }


@router.get("/batches")
def list_import_batches(
    status: str | None = Query(default=None),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    stmt = (
        select(QuestionImportBatch)
        .where(QuestionImportBatch.org_id == admin.org_id)
        .order_by(QuestionImportBatch.id.desc())
        .limit(100)
    )
    if status:
        stmt = stmt.where(QuestionImportBatch.status == status.upper())
    rows = db.scalars(stmt).all()
    return {"items": [_serialize_batch(row) for row in rows], "total": len(rows)}


@router.get("/batches/{batch_id}")
def get_import_batch(
    batch_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    batch = _get_batch_for_admin(db, batch_id, admin)
    payload = _serialize_batch(batch)
    payload["errors"] = list(batch.errors or [])[:200]
    return payload


@router.get("/batches/{batch_id}/errors")
def download_import_batch_errors(
    batch_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    batch = _get_batch_for_admin(db, batch_id, admin)
    errors = [str(item) for item in (batch.errors or [])]
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "导入错误"
    sheet.append(["行号/序号", "错误信息"])
    for index, message in enumerate(errors, start=1):
        sheet.append([index, message])
    if not errors:
        sheet.append([1, "（无错误记录）"])
    stream = BytesIO()
    workbook.save(stream)
    stream.seek(0)
    filename = f"import-batch-{batch.id}-errors.xlsx"
    return StreamingResponse(
        stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": (
                f"attachment; filename=\"{filename}\"; "
                f"filename*=UTF-8''{quote(filename)}"
            ),
        },
    )


@router.post("/batches/{batch_id}/cancel")
def cancel_import_batch(
    batch_id: int,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    batch = _get_batch_for_admin(db, batch_id, admin)
    if batch.status != "PENDING_CONFIRM":
        raise HTTPException(status_code=409, detail="仅待确认批次可以取消")
    batch.status = "CANCELLED"
    batch.finished_at = datetime.now(timezone.utc)
    db.commit()
    return _serialize_batch(batch)


@router.get("/reviews")
def list_import_reviews(
    status: str | None = Query(default="PENDING"),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    _ = admin
    stmt = select(QuestionImportReview).order_by(QuestionImportReview.id.desc())
    if status:
        stmt = stmt.where(QuestionImportReview.status == status.upper())
    rows = db.scalars(stmt.limit(200)).all()
    return {"items": [_serialize_review(row) for row in rows], "total": len(rows)}


@router.post("/reviews/{review_id}/approve")
def approve_import_review(
    review_id: int,
    body: ReviewDecisionIn | None = None,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    review = db.get(QuestionImportReview, review_id)
    if review is None:
        raise HTTPException(status_code=404, detail="审核记录不存在")
    if review.status != "PENDING":
        raise HTTPException(status_code=409, detail="该记录已审核")
    payload = dict(review.payload or {})
    # Ensure unique code if the original code already exists.
    code = payload.get("question_code")
    if code and db.scalars(select(Question.id).where(Question.question_code == code)).first():
        payload["question_code"] = f"{str(code)[:28]}-R{review.id}"
    try:
        validated = QuestionIn.model_validate(
            {key: value for key, value in payload.items() if key in {
                "question_code", "type", "title", "content", "difficulty",
                "answer", "explanation", "tag_ids", "programming", "qa_rubrics",
            }}
        )
        clean = validated.model_dump()
        require_tags(db, clean.get("tag_ids") or [])
        question = persist_question(db, clean, admin)
        review.status = "APPROVED"
        review.reviewed_by = admin.id
        review.reviewed_at = datetime.now(timezone.utc)
        review.created_question_id = question.id
        review.review_note = (body.note if body else None) or review.review_note
        db.commit()
    except ValidationError as exc:
        db.rollback()
        message = "; ".join(f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}" for error in exc.errors())
        raise HTTPException(status_code=422, detail=f"题目校验失败：{message}") from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="题号冲突，审核入库失败") from exc
    except HTTPException:
        db.rollback()
        raise
    except Exception:
        db.rollback()
        raise
    return {"approved": True, "question_id": review.created_question_id, "review": _serialize_review(review)}


@router.post("/reviews/{review_id}/reject")
def reject_import_review(
    review_id: int,
    body: ReviewDecisionIn | None = None,
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    review = db.get(QuestionImportReview, review_id)
    if review is None:
        raise HTTPException(status_code=404, detail="审核记录不存在")
    if review.status != "PENDING":
        raise HTTPException(status_code=409, detail="该记录已审核")
    review.status = "REJECTED"
    review.reviewed_by = admin.id
    review.reviewed_at = datetime.now(timezone.utc)
    review.review_note = (body.note if body else None) or "已拒绝入库"
    db.commit()
    return {"rejected": True, "review": _serialize_review(review)}


def _truthy_cell(value: object) -> bool:
    text = str(value or "").strip().lower()
    return text in {"1", "true", "yes", "y", "是", "对", "正确", "隐藏"}


def _find_sheet_name(sheetnames: list[str], aliases: frozenset[str]) -> str | None:
    lowered = {name.lower(): name for name in sheetnames}
    for alias in aliases:
        if alias in sheetnames:
            return alias
        if alias.lower() in lowered:
            return lowered[alias.lower()]
    return None


def _map_detail_headers(headers: list[str]) -> list[str] | None:
    mapped: list[str] = []
    for header in headers:
        label = str(header or "").replace("\ufeff", "").strip()
        if not label:
            continue
        key = DETAIL_HEADER_ALIASES.get(label) or DETAIL_HEADER_ALIASES.get(label.lower())
        if not key:
            return None
        mapped.append(key)
    return mapped or None


def _iter_detail_rows(workbook, sheet_name: str | None) -> list[dict]:
    if not sheet_name or sheet_name not in workbook.sheetnames:
        return []
    sheet = workbook[sheet_name]
    rows = sheet.iter_rows(values_only=True)
    headers = [
        (str(value).replace("\ufeff", "").strip() if value is not None else "")
        for value in next(rows, ())
    ]
    keys = _map_detail_headers(headers)
    if keys is None or "question_code" not in keys:
        return []
    items: list[dict] = []
    for values in rows:
        if not any(value is not None and str(value).strip() for value in values):
            continue
        cells = list(values[: len(keys)])
        padded = cells + [None] * max(0, len(keys) - len(cells))
        raw = dict(zip(keys, padded, strict=False))
        code = str(raw.get("question_code") or "").strip()
        if not code:
            continue
        raw["question_code"] = code
        items.append(raw)
    return items


def _merge_excel_detail_sheets(
    questions: list[dict],
    *,
    options_rows: list[dict],
    fill_rows: list[dict],
    case_rows: list[dict],
    rubric_rows: list[dict],
) -> list[str]:
    """Mutate question payloads with detail-sheet data. Returns warnings."""
    by_code = {item["question_code"]: item for item in questions}
    warnings: list[str] = []

    options_by_code: dict[str, list[dict]] = {}
    for row in options_rows:
        options_by_code.setdefault(row["question_code"], []).append(row)
    for code, rows in options_by_code.items():
        item = by_code.get(code)
        if item is None:
            warnings.append(f"选项表题号 {code} 在主表中不存在，已忽略")
            continue
        if item["type"] not in {"SINGLE_CHOICE", "MULTIPLE_CHOICE"}:
            warnings.append(f"选项表题号 {code} 不是选择题，已忽略")
            continue
        rows_sorted = sorted(
            rows,
            key=lambda row: (
                int(row["sort_order"]) if str(row.get("sort_order") or "").strip().isdigit() else 10**9,
                str(row.get("option_key") or ""),
            ),
        )
        lines: list[str] = []
        correct: list[str] = []
        for row in rows_sorted:
            key = str(row.get("option_key") or "").strip().upper()
            text = str(row.get("option_content") or "").strip()
            if not key or not text:
                continue
            lines.append(f"{key}. {text}")
            if _truthy_cell(row.get("is_correct")):
                correct.append(key)
        if lines:
            stem = str(item.get("content") or "").rstrip()
            # Avoid duplicating options already embedded in the stem.
            if not any(re.search(rf"(?m)^\s*{re.escape(line.split('.', 1)[0])}\s*[.．、]", stem) for line in lines[:1]):
                item["content"] = f"{stem}\n" + "\n".join(lines) if stem else "\n".join(lines)
            if item.get("answer") in (None, "", []):
                if item["type"] == "SINGLE_CHOICE" and correct:
                    item["answer"] = correct[0]
                elif item["type"] == "MULTIPLE_CHOICE" and correct:
                    item["answer"] = correct

    fill_by_code: dict[str, list[dict]] = {}
    for row in fill_rows:
        fill_by_code.setdefault(row["question_code"], []).append(row)
    for code, rows in fill_by_code.items():
        item = by_code.get(code)
        if item is None:
            warnings.append(f"填空答案表题号 {code} 在主表中不存在，已忽略")
            continue
        if item["type"] != "FILL_BLANK":
            warnings.append(f"填空答案表题号 {code} 不是填空题，已忽略")
            continue
        rows_sorted = sorted(
            rows,
            key=lambda row: int(row["blank_index"]) if str(row.get("blank_index") or "").strip().isdigit() else 10**9,
        )
        answers: list[str] = []
        for row in rows_sorted:
            raw = str(row.get("acceptable_answers") or "").strip()
            if not raw:
                continue
            # One blank may list alternates with ; — keep first as canonical for bank.
            primary = re.split(r"[;；]", raw)[0].strip()
            if primary:
                answers.append(primary)
        if answers:
            item["answer"] = answers if len(answers) > 1 else answers[0]

    cases_by_code: dict[str, list[dict]] = {}
    for row in case_rows:
        cases_by_code.setdefault(row["question_code"], []).append(row)
    for code, rows in cases_by_code.items():
        item = by_code.get(code)
        if item is None:
            warnings.append(f"编程用例表题号 {code} 在主表中不存在，已忽略")
            continue
        if item["type"] != "PROGRAMMING":
            warnings.append(f"编程用例表题号 {code} 不是编程题，已忽略")
            continue
        programming = dict(item.get("programming") or {})
        programming.setdefault("allowed_languages", list(DEFAULT_PROG_LANGUAGES))
        programming.setdefault("time_limit_ms", 2000)
        programming.setdefault("memory_limit_kb", 131072)
        test_cases: list[dict] = []
        for row in rows:
            try:
                score = int(str(row.get("score_weight") or "1").strip() or "1")
            except ValueError:
                score = 1
            test_cases.append(
                {
                    "input_data": str(row.get("input_data") or ""),
                    "expected_output": str(row.get("expected_output") or ""),
                    "is_public": not _truthy_cell(row.get("is_hidden")),
                    "score": max(0, score),
                }
            )
        if test_cases:
            programming["test_cases"] = test_cases
            item["programming"] = programming
            item["answer"] = None

    rubrics_by_code: dict[str, list[dict]] = {}
    for row in rubric_rows:
        rubrics_by_code.setdefault(row["question_code"], []).append(row)
    for code, rows in rubrics_by_code.items():
        item = by_code.get(code)
        if item is None:
            warnings.append(f"问答评分表题号 {code} 在主表中不存在，已忽略")
            continue
        if item["type"] != "SHORT_ANSWER":
            warnings.append(f"问答评分表题号 {code} 不是问答题，已忽略")
            continue
        rubrics: list[dict] = []
        for row in rows:
            title = str(row.get("criterion") or "").strip()
            if not title:
                continue
            try:
                points = int(str(row.get("points") or "0").strip() or "0")
            except ValueError:
                points = 0
            rubrics.append(
                {
                    "title": title[:200],
                    "points": max(0, points),
                    "description": str(row.get("reference_answer") or "").strip() or None,
                }
            )
        if rubrics:
            item["qa_rubrics"] = rubrics

    return warnings


def _detail_sheet_names(sheet_names: list[str]) -> tuple[str | None, str | None, str | None, str | None]:
    return (
        _find_sheet_name(sheet_names, DETAIL_SHEET_NAMES["options"]),
        _find_sheet_name(sheet_names, DETAIL_SHEET_NAMES["fill_answers"]),
        _find_sheet_name(sheet_names, DETAIL_SHEET_NAMES["program_cases"]),
        _find_sheet_name(sheet_names, DETAIL_SHEET_NAMES["qa_rubrics"]),
    )


_OOXML_NS = {
    "main": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
    "xdr": "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing",
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
}
_REL_OFFICE_DOC = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
_REL_WORKSHEET = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet"
_REL_DRAWING = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/drawing"
_REL_IMAGE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"


def _zip_resolve(base: str, target: str) -> str:
    text = str(target or "").replace("\\", "/")
    # Package-absolute targets like /xl/media/image1.png
    if text.startswith("/"):
        text = text.lstrip("/")
        base_dir = ""
    else:
        base_dir = str(Path(base).parent).replace("\\", "/")
        if base_dir == ".":
            base_dir = ""
    joined = f"{base_dir}/{text}" if base_dir else text
    parts: list[str] = []
    for part in joined.split("/"):
        if not part or part == ".":
            continue
        if part == "..":
            if parts:
                parts.pop()
            continue
        parts.append(part)
    return "/".join(parts)


def _parse_rels(archive: ZipFile, rels_path: str) -> dict[str, tuple[str, str]]:
    """Return {rId: (Type, Target)} for a .rels part."""
    if rels_path not in archive.namelist():
        return {}
    root = ET.fromstring(archive.read(rels_path))
    mapping: dict[str, tuple[str, str]] = {}
    for rel in root:
        rid = rel.attrib.get("Id")
        rel_type = rel.attrib.get("Type") or ""
        target = rel.attrib.get("Target") or ""
        if rid and target:
            mapping[rid] = (rel_type, target)
    return mapping


def _xml_local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _parse_a1_cell_ref(ref: str) -> tuple[str, int] | None:
    match = re.fullmatch(r"([A-Za-z]+)(\d+)", str(ref or "").strip())
    if not match:
        return None
    return match.group(1).upper(), int(match.group(2))


def _load_shared_strings(archive: ZipFile) -> list[str]:
    path = "xl/sharedStrings.xml"
    if path not in set(archive.namelist()):
        return []
    root = ET.fromstring(archive.read(path))
    strings: list[str] = []
    for si in root:
        if _xml_local_name(si.tag) != "si":
            continue
        parts = [node.text or "" for node in si.iter() if _xml_local_name(node.tag) == "t"]
        strings.append("".join(parts))
    return strings


def _load_dispimg_bytes_by_id(archive: ZipFile) -> dict[str, tuple[bytes, str]]:
    """Map DISPIMG id → (bytes, ext) from xl/cellimages.xml (+ rels → media)."""
    names = set(archive.namelist())
    cellimages_path = next((name for name in ("xl/cellimages.xml", "xl/cellImages.xml") if name in names), None)
    if cellimages_path is None:
        return {}
    rels_path = str(Path(cellimages_path).parent / "_rels" / f"{Path(cellimages_path).name}.rels").replace("\\", "/")
    rels = _parse_rels(archive, rels_path)
    if not rels:
        return {}
    root = ET.fromstring(archive.read(cellimages_path))
    out: dict[str, tuple[bytes, str]] = {}
    for pic in root.iter():
        if _xml_local_name(pic.tag) != "pic":
            continue
        image_id: str | None = None
        embed: str | None = None
        for child in pic.iter():
            local = _xml_local_name(child.tag)
            if local == "cNvPr" and image_id is None:
                image_id = child.attrib.get("name")
            elif local == "blip" and embed is None:
                embed = child.attrib.get(f"{{{_OOXML_NS['r']}}}embed") or child.attrib.get("embed")
        if not image_id or not embed or embed not in rels:
            continue
        _, media_target = rels[embed]
        media_path = _zip_resolve(cellimages_path, media_target)
        if media_path not in names:
            continue
        data = archive.read(media_path)
        if not data or len(data) > MAX_UPLOAD_BYTES:
            continue
        ext = Path(media_path).suffix.lower() or ".png"
        if ext not in IMAGE_CONTENT_TYPES and ext not in _ZIP_IMAGE_SUFFIXES:
            continue
        out[image_id] = (data, ext)
    return out


def _scan_sheet_dispimg_ids_by_row(
    archive: ZipFile,
    sheet_path: str,
    shared_strings: list[str],
) -> dict[int, list[str]]:
    """Find DISPIMG ids referenced by cells on a worksheet (1-based row → ids)."""
    names = set(archive.namelist())
    if sheet_path not in names:
        return {}
    root = ET.fromstring(archive.read(sheet_path))
    by_row: dict[int, list[str]] = {}
    for cell in root.iter():
        if _xml_local_name(cell.tag) != "c":
            continue
        parsed = _parse_a1_cell_ref(cell.attrib.get("r") or "")
        if parsed is None:
            continue
        _, row_1based = parsed
        if row_1based < 2:
            continue
        texts: list[str] = []
        for child in cell:
            local = _xml_local_name(child.tag)
            if local == "f" and child.text:
                texts.append(child.text)
            elif local == "v" and child.text is not None:
                if cell.attrib.get("t") == "s":
                    try:
                        texts.append(shared_strings[int(child.text)])
                    except (ValueError, IndexError):
                        continue
                else:
                    texts.append(child.text)
        for text in texts:
            for image_id in _DISPIMG_RE.findall(text):
                bucket = by_row.setdefault(row_1based, [])
                if image_id not in bucket:
                    bucket.append(image_id)
    return by_row


def _merge_embedded_image_maps(
    base: dict[str, dict[int, list[tuple[bytes, str]]]],
    extra: dict[str, dict[int, list[tuple[bytes, str]]]],
) -> dict[str, dict[int, list[tuple[bytes, str]]]]:
    for sheet_name, rows in extra.items():
        for row_1based, blobs in rows.items():
            bucket = base.setdefault(sheet_name, {}).setdefault(row_1based, [])
            seen = {item[0] for item in bucket}
            for blob in blobs:
                if blob[0] in seen:
                    continue
                bucket.append(blob)
                seen.add(blob[0])
    return base


def _extract_floating_images_from_archive(
    archive: ZipFile,
    *,
    workbook_path: str,
    workbook_rels: dict[str, tuple[str, str]],
    sheets_el,
) -> dict[str, dict[int, list[tuple[bytes, str]]]]:
    result: dict[str, dict[int, list[tuple[bytes, str]]]] = {}
    names = set(archive.namelist())
    for sheet_el in sheets_el.findall(f"{{{_OOXML_NS['main']}}}sheet"):
        title = sheet_el.attrib.get("name") or ""
        rid = sheet_el.attrib.get(f"{{{_OOXML_NS['r']}}}id")
        if not title or not rid or rid not in workbook_rels:
            continue
        _, sheet_target = workbook_rels[rid]
        sheet_path = _zip_resolve(workbook_path, sheet_target)
        sheet_rels_path = str(Path(sheet_path).parent / "_rels" / f"{Path(sheet_path).name}.rels").replace(
            "\\", "/"
        )
        sheet_rels = _parse_rels(archive, sheet_rels_path)
        drawing_targets = [
            target
            for rel_type, target in sheet_rels.values()
            if rel_type == _REL_DRAWING or "drawing" in (rel_type or "").lower()
        ]
        for drawing_target in drawing_targets:
            drawing_path = _zip_resolve(sheet_path, drawing_target)
            if drawing_path not in names:
                continue
            drawing_rels_path = str(
                Path(drawing_path).parent / "_rels" / f"{Path(drawing_path).name}.rels"
            ).replace("\\", "/")
            drawing_rels = _parse_rels(archive, drawing_rels_path)
            drawing_root = ET.fromstring(archive.read(drawing_path))
            for anchor in list(drawing_root):
                tag = anchor.tag.rsplit("}", 1)[-1]
                if tag not in {"twoCellAnchor", "oneCellAnchor", "absoluteAnchor"}:
                    continue
                from_el = anchor.find(f"{{{_OOXML_NS['xdr']}}}from")
                if from_el is None:
                    continue
                row_el = from_el.find(f"{{{_OOXML_NS['xdr']}}}row")
                if row_el is None or row_el.text is None:
                    continue
                try:
                    row_1based = int(row_el.text) + 1
                except ValueError:
                    continue
                if row_1based < 2:
                    continue
                blip = None
                for cand in anchor.iter():
                    if cand.tag == f"{{{_OOXML_NS['a']}}}blip":
                        blip = cand
                        break
                if blip is None:
                    continue
                embed = blip.attrib.get(f"{{{_OOXML_NS['r']}}}embed")
                if not embed or embed not in drawing_rels:
                    continue
                rel_type, media_target = drawing_rels[embed]
                if rel_type and rel_type != _REL_IMAGE and "image" not in rel_type.lower():
                    continue
                media_path = _zip_resolve(drawing_path, media_target)
                if media_path not in names:
                    continue
                data = archive.read(media_path)
                if not data or len(data) > MAX_UPLOAD_BYTES:
                    continue
                ext = Path(media_path).suffix.lower() or ".png"
                if ext not in IMAGE_CONTENT_TYPES and ext not in _ZIP_IMAGE_SUFFIXES:
                    continue
                result.setdefault(title, {}).setdefault(row_1based, []).append((data, ext))
    return result


def _extract_dispimg_images_from_archive(
    archive: ZipFile,
    *,
    workbook_path: str,
    workbook_rels: dict[str, tuple[str, str]],
    sheets_el,
) -> dict[str, dict[int, list[tuple[bytes, str]]]]:
    """Map WPS/Excel in-cell DISPIMG pictures to sheet → row → blobs."""
    result: dict[str, dict[int, list[tuple[bytes, str]]]] = {}
    id_to_blob = _load_dispimg_bytes_by_id(archive)
    if not id_to_blob:
        return result
    shared_strings = _load_shared_strings(archive)
    for sheet_el in sheets_el.findall(f"{{{_OOXML_NS['main']}}}sheet"):
        title = sheet_el.attrib.get("name") or ""
        rid = sheet_el.attrib.get(f"{{{_OOXML_NS['r']}}}id")
        if not title or not rid or rid not in workbook_rels:
            continue
        _, sheet_target = workbook_rels[rid]
        sheet_path = _zip_resolve(workbook_path, sheet_target)
        row_ids = _scan_sheet_dispimg_ids_by_row(archive, sheet_path, shared_strings)
        for row_1based, image_ids in row_ids.items():
            for image_id in image_ids:
                blob = id_to_blob.get(image_id)
                if blob is None:
                    continue
                result.setdefault(title, {}).setdefault(row_1based, []).append(blob)
    return result


def extract_xlsx_embedded_images(content: bytes) -> dict[str, dict[int, list[tuple[bytes, str]]]]:
    """Map embedded pictures in an .xlsx to sheet title → 1-based row → [(bytes, ext)].

    Supports:
    - Floating pictures (Excel/WPS「插入 → 图片 → 此工作表」) via drawing anchors
    - In-cell pictures (WPS/Excel DISPIMG + xl/cellimages.xml)
    """
    result: dict[str, dict[int, list[tuple[bytes, str]]]] = {}
    try:
        archive = ZipFile(BytesIO(content))
    except BadZipFile:
        return result
    with archive:
        names = set(archive.namelist())
        package_rels = _parse_rels(archive, "_rels/.rels")
        workbook_path = next(
            (
                _zip_resolve("", target)
                for rel_type, target in package_rels.values()
                if rel_type == _REL_OFFICE_DOC or target.endswith("workbook.xml")
            ),
            "xl/workbook.xml",
        )
        if workbook_path not in names:
            return result
        workbook_rels_path = str(Path(workbook_path).parent / "_rels" / f"{Path(workbook_path).name}.rels").replace(
            "\\", "/"
        )
        workbook_rels = _parse_rels(archive, workbook_rels_path)
        wb_root = ET.fromstring(archive.read(workbook_path))
        sheets_el = wb_root.find(f"{{{_OOXML_NS['main']}}}sheets")
        if sheets_el is None:
            return result
        floating = _extract_floating_images_from_archive(
            archive,
            workbook_path=workbook_path,
            workbook_rels=workbook_rels,
            sheets_el=sheets_el,
        )
        dispimg = _extract_dispimg_images_from_archive(
            archive,
            workbook_path=workbook_path,
            workbook_rels=workbook_rels,
            sheets_el=sheets_el,
        )
        result = _merge_embedded_image_maps(floating, dispimg)
    return result


def _inject_embedded_images_into_content(
    content: str,
    *,
    blobs: list[tuple[bytes, str]],
    db: Session,
    admin: User,
    name_prefix: str,
) -> tuple[str, int]:
    if not blobs:
        return content, 0
    refs: list[str] = []
    for index, (data, ext) in enumerate(blobs, start=1):
        content_type = IMAGE_CONTENT_TYPES.get(ext) or IMAGE_CONTENT_TYPES.get(".png", "image/png")
        ref = _store_image_asset(
            db,
            admin=admin,
            data=data,
            original_name=f"{name_prefix}-{index}{ext}",
            content_type=content_type,
        )
        refs.append(f"![题目图片]({ref})")
    return _append_images_to_stem(content, refs), len(refs)


def _parse_typed_excel_sheets(
    workbook,
    *,
    has_detail: bool,
    embedded_images: dict[str, dict[int, list[tuple[bytes, str]]]] | None = None,
    db: Session | None = None,
    admin: User | None = None,
) -> tuple[list[tuple[int, dict]], list[str], int]:
    """Parse official per-type sheets. Returns (parsed, errors, embedded_image_count)."""
    parsed: list[tuple[int, dict]] = []
    errors: list[str] = []
    embedded_count = 0
    images = embedded_images or {}
    for sheet_name in TYPE_SHEET_ORDER:
        if sheet_name not in workbook.sheetnames:
            continue
        qtype = TYPE_SHEET_TYPES[sheet_name]
        sheet = workbook[sheet_name]
        rows = sheet.iter_rows(values_only=True)
        headers = [
            (str(value).replace("\ufeff", "").strip() if value is not None else "")
            for value in next(rows, ())
        ]
        header_keys = resolve_type_sheet_headers(headers)
        if header_keys is None:
            actual = [item for item in headers if item and item not in HELPER_HEADER_LABELS]
            errors.append(f"「{sheet_name}」表表头无法识别：{', '.join(actual) or '（空）'}")
            continue
        for local_row, values in enumerate(rows, start=2):
            if len(parsed) >= MAX_ROWS:
                errors.append(f"最多支持 {MAX_ROWS} 道题目")
                return parsed, errors, embedded_count
            cells = list(values[: len(header_keys)])
            padded = cells + [None] * max(0, len(header_keys) - len(cells))
            if not any(value is not None and str(value).strip() for value in padded):
                continue
            raw = dict(zip(header_keys, padded, strict=False))
            expanded = expand_type_sheet_raw(raw, qtype)
            if db is not None and admin is not None:
                blobs = images.get(sheet_name, {}).get(local_row, [])
                expanded["content"], added = _inject_embedded_images_into_content(
                    str(expanded.get("content") or ""),
                    blobs=blobs,
                    db=db,
                    admin=admin,
                    name_prefix=f"excel-{sheet_name}-r{local_row}",
                )
                embedded_count += added
            ordered = [expanded.get(key) for key in HEADERS]
            ordered[1] = sheet_name
            label = f"{sheet_name}第 {local_row} 行"
            payload, error = normalize_row(
                ordered,
                local_row,
                header_keys=HEADERS,
                validate=not has_detail,
                defer_answer=has_detail,
            )
            if error:
                errors.append(error.replace(f"第 {local_row} 行", label, 1))
            elif payload:
                parsed.append((local_row, payload))
    return parsed, errors, embedded_count


def _parse_legacy_main_sheet(
    workbook,
    *,
    has_detail: bool,
    embedded_images: dict[str, dict[int, list[tuple[bytes, str]]]] | None = None,
    db: Session | None = None,
    admin: User | None = None,
) -> tuple[list[tuple[int, dict]], list[str], int]:
    if "题目" in workbook.sheetnames:
        sheet = workbook["题目"]
    elif "Questions" in workbook.sheetnames:
        sheet = workbook["Questions"]
    elif "questions" in workbook.sheetnames:
        sheet = workbook["questions"]
    else:
        sheet = workbook.active
    sheet_title = sheet.title

    rows = sheet.iter_rows(values_only=True)
    headers = [
        (str(value).replace("\ufeff", "").strip() if value is not None else "")
        for value in next(rows, ())
    ]
    header_keys = resolve_import_headers(headers)
    if header_keys is None:
        actual = [item for item in headers if item and item not in HELPER_HEADER_LABELS]
        raise HTTPException(
            status_code=422,
            detail={
                "message": "模板列不匹配，请重新下载中文导入模板（按题型分表，或使用旧版「题目」表）",
                "expected_type_sheets": TYPE_SHEET_ORDER,
                "expected_legacy": CHINESE_HEADERS,
                "also_accepted": LEGACY_CHINESE_HEADERS,
                "actual": actual,
            },
        )
    parsed: list[tuple[int, dict]] = []
    errors: list[str] = []
    embedded_count = 0
    images = embedded_images or {}
    for row_number, values in enumerate(rows, start=2):
        if row_number > MAX_ROWS + 1:
            errors.append(f"最多支持 {MAX_ROWS} 道题目")
            break
        cells = list(values[: len(header_keys)])
        padded = cells + [None] * max(0, len(header_keys) - len(cells))
        if db is not None and admin is not None and any(
            value is not None and str(value).strip() for value in padded
        ):
            # Inject into content cell before normalize when images exist on this row.
            blobs = images.get(sheet_title, {}).get(row_number, [])
            if blobs and "content" in header_keys:
                content_idx = header_keys.index("content")
                while len(padded) <= content_idx:
                    padded.append(None)
                new_content, added = _inject_embedded_images_into_content(
                    str(padded[content_idx] or ""),
                    blobs=blobs,
                    db=db,
                    admin=admin,
                    name_prefix=f"excel-{sheet_title}-r{row_number}",
                )
                padded[content_idx] = new_content
                embedded_count += added
        payload, error = normalize_row(
            padded,
            row_number,
            header_keys=header_keys,
            validate=not has_detail,
            defer_answer=has_detail,
        )
        if error:
            errors.append(error)
        elif payload:
            parsed.append((row_number, payload))
    return parsed, errors, embedded_count


def _finalize_excel_parse(
    db: Session,
    *,
    parsed: list[tuple[int, dict]],
    errors: list[str],
    options_rows: list[dict],
    fill_rows: list[dict],
    case_rows: list[dict],
    rubric_rows: list[dict],
    has_detail: bool,
) -> dict:
    if not parsed and not errors:
        raise HTTPException(status_code=422, detail="文件中没有可导入的题目")

    merge_warnings = _merge_excel_detail_sheets(
        [payload for _, payload in parsed],
        options_rows=options_rows,
        fill_rows=fill_rows,
        case_rows=case_rows,
        rubric_rows=rubric_rows,
    )

    if has_detail:
        kept: list[tuple[int, dict]] = []
        for row_number, payload in parsed:
            try:
                validated = QuestionIn.model_validate(
                    {
                        key: value
                        for key, value in payload.items()
                        if key not in {"tag_names", "score"}
                    }
                )
                next_payload = {
                    **validated.model_dump(),
                    "tag_names": payload.get("tag_names") or [],
                }
                if "score" in payload:
                    next_payload["score"] = payload["score"]
                kept.append((row_number, next_payload))
            except ValidationError as exc:
                message = "; ".join(
                    f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}" for error in exc.errors()
                )
                errors.append(f"第 {row_number} 行（合并明细后）校验失败：{message}")
        parsed = kept

    codes = [payload["question_code"] for _, payload in parsed]
    duplicate_codes = {code for code in codes if codes.count(code) > 1}
    existing = (
        set(db.scalars(select(Question.question_code).where(Question.question_code.in_(codes))).all())
        if codes
        else set()
    )
    questions: list[dict] = []
    for row_number, payload in parsed:
        row_errors: list[str] = []
        if payload["question_code"] in duplicate_codes:
            row_errors.append(f"第 {row_number} 行题号在文件内重复：{payload['question_code']}")
        elif payload["question_code"] in existing:
            row_errors.append(f"第 {row_number} 行题号已存在：{payload['question_code']}")
        tag_ids, tag_errors = resolve_tag_ids(db, payload["tag_names"])
        payload["tag_ids"] = tag_ids
        for tag_error in tag_errors:
            row_errors.append(f"第 {row_number} 行{tag_error}")
        if row_errors:
            errors.extend(row_errors)
            continue
        item = dict(payload)
        item.pop("tag_names", None)
        item["content_hash"] = content_fingerprint(
            question_type=item["type"],
            title=item["title"],
            content=item["content"],
            answer=item.get("answer"),
        )
        item["warnings"] = list(merge_warnings) if merge_warnings else []
        item["is_duplicate"] = False
        item["duplicate_of_id"] = None
        item["duplicate_of_code"] = None
        item["force_import"] = False
        questions.append(item)
    if merge_warnings and not questions:
        errors.extend(merge_warnings)
    return {
        "questions": questions,
        "errors": errors,
        "detail_warnings": merge_warnings,
        "has_detail_sheets": has_detail,
    }


def _parse_excel_bytes(content: bytes, db: Session, admin: User | None = None) -> dict:
    """Parse Excel workbook (typed sheets or legacy main sheet + optional detail sheets).

    Does not write questions. Row-level problems go into ``errors`` while still
    returning successfully normalized rows (for preview / partial confirm).
    When ``admin`` is provided, in-cell (DISPIMG) and floating pictures in the
    workbook are extracted, stored as question assets, and appended to the stem.
    """
    if not content.startswith(b"PK\x03\x04"):
        raise HTTPException(status_code=422, detail="文件不是有效的 .xlsx 工作簿")
    embedded_images = extract_xlsx_embedded_images(content) if admin is not None else {}
    try:
        workbook = load_workbook(BytesIO(content), read_only=True, data_only=True)
        sheet_names = list(workbook.sheetnames)
        options_name, fill_name, cases_name, rubrics_name = _detail_sheet_names(sheet_names)
        has_detail = any([options_name, fill_name, cases_name, rubrics_name])

        typed_present = [name for name in TYPE_SHEET_ORDER if name in workbook.sheetnames]
        if typed_present:
            parsed, errors, embedded_count = _parse_typed_excel_sheets(
                workbook,
                has_detail=has_detail,
                embedded_images=embedded_images,
                db=db,
                admin=admin,
            )
        else:
            parsed, errors, embedded_count = _parse_legacy_main_sheet(
                workbook,
                has_detail=has_detail,
                embedded_images=embedded_images,
                db=db,
                admin=admin,
            )

        options_rows = _iter_detail_rows(workbook, options_name)
        fill_rows = _iter_detail_rows(workbook, fill_name)
        case_rows = _iter_detail_rows(workbook, cases_name)
        rubric_rows = _iter_detail_rows(workbook, rubrics_name)
        workbook.close()
    except HTTPException:
        raise
    except (InvalidFileException, ValueError, OSError, KeyError) as exc:
        raise HTTPException(status_code=422, detail="Excel 文件无法读取，请检查文件格式") from exc
    except Exception as exc:
        raise HTTPException(status_code=422, detail="Excel 文件内容无效") from exc

    result = _finalize_excel_parse(
        db,
        parsed=parsed,
        errors=errors,
        options_rows=options_rows,
        fill_rows=fill_rows,
        case_rows=case_rows,
        rubric_rows=rubric_rows,
        has_detail=has_detail,
    )
    result["embedded_image_count"] = embedded_count
    return result


_ASSET_MD_REF = re.compile(
    r"(!?\[[^\]]*\]\(\s*)((?:\.?/)?assets/[^)\s]+)(\s*\))",
    re.IGNORECASE,
)
_ASSET_BARE_REF = re.compile(r"(?<!\()((?:\.?/)?assets/[A-Za-z0-9._\-/\u4e00-\u9fff]+)", re.IGNORECASE)
_ZIP_IMAGE_SUFFIXES = {".jpg", ".jpeg", ".png", ".gif", ".webp"}


def _normalize_asset_relpath(value: str) -> str:
    text = str(value or "").strip().replace("\\", "/")
    while text.startswith("./"):
        text = text[2:]
    if text.lower().startswith("assets/"):
        text = "assets/" + text.split("/", 1)[1]
    return text


def _unpack_excel_upload(content: bytes, filename: str) -> tuple[bytes, dict[str, bytes], list[str]]:
    """Return (xlsx_bytes, assets_by_relpath, warnings). Plain .xlsx has empty assets."""
    suffix = Path(filename).suffix.lower()
    if suffix == ".xlsx":
        return content, {}, []
    if suffix != ".zip":
        raise HTTPException(status_code=422, detail="请上传 .xlsx 或包含 questions.xlsx 的 .zip 压缩包")
    warnings: list[str] = []
    try:
        archive = ZipFile(BytesIO(content))
    except BadZipFile as exc:
        raise HTTPException(status_code=422, detail="ZIP 文件无法读取") from exc
    with archive:
        names = [name for name in archive.namelist() if not name.endswith("/") and not Path(name).name.startswith(".")]
        xlsx_candidates = [
            name
            for name in names
            if name.lower().endswith(".xlsx") and not Path(name).name.startswith("~$")
        ]
        if not xlsx_candidates:
            raise HTTPException(status_code=422, detail="ZIP 中未找到 .xlsx 题目表（例如 questions.xlsx）")
        preferred = next(
            (
                name
                for name in xlsx_candidates
                if Path(name).name.lower() in {"questions.xlsx", "题目.xlsx", "题目导入模板.xlsx"}
            ),
            None,
        )
        xlsx_name = preferred or next(
            (name for name in xlsx_candidates if "/" not in name.rstrip("/")),
            xlsx_candidates[0],
        )
        xlsx_bytes = archive.read(xlsx_name)
        assets: dict[str, bytes] = {}
        for name in names:
            normalized = name.replace("\\", "/")
            parts = normalized.split("/")
            if "assets" not in [part.lower() for part in parts[:-1]]:
                continue
            # Keep path from the assets/ segment onward.
            lower_parts = [part.lower() for part in parts]
            idx = lower_parts.index("assets")
            rel = "/".join(["assets", *parts[idx + 1 :]])
            ext = Path(rel).suffix.lower()
            if ext not in _ZIP_IMAGE_SUFFIXES:
                warnings.append(f"已跳过不支持的资源：{rel}")
                continue
            data = archive.read(name)
            if not data:
                warnings.append(f"资源为空已跳过：{rel}")
                continue
            if len(data) > MAX_UPLOAD_BYTES:
                warnings.append(f"资源超过大小限制已跳过：{rel}")
                continue
            assets[rel] = data
            # Also index by basename under assets/ for loose references.
            assets.setdefault(f"assets/{Path(rel).name}", data)
        if not assets:
            warnings.append("ZIP 中未找到 assets 图片目录；题干中的 assets/ 引用将无法替换")
        else:
            warnings.append(f"已从 ZIP 读取 {len({k for k in assets if k.count('/') == 1})} 个 assets 图片")
        return xlsx_bytes, assets, warnings


def _rewrite_excel_asset_refs(
    text: str,
    *,
    assets: dict[str, bytes],
    db: Session,
    admin: User,
    cache: dict[str, str],
    missing: set[str],
) -> str:
    if not text or ("assets/" not in text.lower() and "assets\\" not in text.lower()):
        return text

    def resolve(ref: str) -> str:
        key = _normalize_asset_relpath(ref)
        if key in cache:
            return cache[key]
        data = assets.get(key) or assets.get(key.lower())
        if data is None:
            # case-insensitive fallback
            lowered = {k.lower(): k for k in assets}
            real = lowered.get(key.lower())
            data = assets.get(real) if real else None
        if data is None:
            missing.add(key)
            return ref
        suffix = Path(key).suffix.lower() or ".png"
        content_type = IMAGE_CONTENT_TYPES.get(suffix, "application/octet-stream")
        ref_url = _store_image_asset(
            db,
            admin=admin,
            data=data,
            original_name=Path(key).name,
            content_type=content_type,
        )
        cache[key] = ref_url
        return ref_url

    def md_repl(match: re.Match[str]) -> str:
        return f"{match.group(1)}{resolve(match.group(2))}{match.group(3)}"

    rewritten = _ASSET_MD_REF.sub(md_repl, text)

    def bare_repl(match: re.Match[str]) -> str:
        return resolve(match.group(1))

    # Avoid rewriting already-replaced asset:// or markdown targets twice.
    rewritten = _ASSET_BARE_REF.sub(bare_repl, rewritten)
    return rewritten


def _apply_zip_assets_to_questions(
    questions: list[dict],
    assets: dict[str, bytes],
    db: Session,
    admin: User,
) -> tuple[list[str], int]:
    if not assets:
        missing: set[str] = set()
        for item in questions:
            for field in ("content", "explanation"):
                value = item.get(field)
                if isinstance(value, str) and "assets/" in value.lower():
                    for match in _ASSET_MD_REF.finditer(value):
                        missing.add(_normalize_asset_relpath(match.group(2)))
                    for match in _ASSET_BARE_REF.finditer(value):
                        missing.add(_normalize_asset_relpath(match.group(1)))
        return [f"题干引用了缺失图片：{path}" for path in sorted(missing)], 0

    cache: dict[str, str] = {}
    missing: set[str] = set()
    for item in questions:
        if isinstance(item.get("content"), str):
            item["content"] = _rewrite_excel_asset_refs(
                item["content"], assets=assets, db=db, admin=admin, cache=cache, missing=missing
            )
        if isinstance(item.get("explanation"), str):
            item["explanation"] = _rewrite_excel_asset_refs(
                item["explanation"], assets=assets, db=db, admin=admin, cache=cache, missing=missing
            )
        item["content_hash"] = content_fingerprint(
            question_type=item["type"],
            title=item["title"],
            content=item["content"],
            answer=item.get("answer"),
        )
    warnings: list[str] = []
    if cache:
        warnings.append(f"已将 {len(cache)} 张图片写入系统并替换为 asset:// 引用")
    for path in sorted(missing):
        warnings.append(f"题干引用了缺失图片：{path}")
    return warnings, len(cache)


@router.post("/excel/preview")
async def preview_excel_questions(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Parse Excel or ZIP(xlsx+assets) without writing questions; rewrite image refs."""
    if not file.filename:
        raise HTTPException(status_code=422, detail="请上传 .xlsx 或 .zip 文件")
    suffix = Path(file.filename).suffix.lower()
    if suffix not in {".xlsx", ".zip"}:
        raise HTTPException(status_code=422, detail="请上传 .xlsx 或包含 questions.xlsx 的 .zip 压缩包")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="文件不能超过 10 MB")
    xlsx_bytes, assets, pack_warnings = _unpack_excel_upload(content, file.filename)
    parsed = _parse_excel_bytes(xlsx_bytes, db, admin=admin)
    asset_warnings, assets_rewritten = _apply_zip_assets_to_questions(
        parsed["questions"], assets, db, admin
    )
    embedded_count = int(parsed.get("embedded_image_count") or 0)
    if embedded_count:
        asset_warnings = [
            f"已从 Excel 内嵌图片提取 {embedded_count} 张并写入题库",
            *asset_warnings,
        ]
        assets_rewritten += embedded_count
    if not parsed["questions"]:
        raise HTTPException(
            status_code=422,
            detail={
                "message": "没有可确认导入的题目",
                "errors": parsed["errors"],
            },
        )
    annotated = annotate_duplicates(db, parsed["questions"])
    batch = _create_import_batch(
        db,
        admin=admin,
        source_name=file.filename,
        source_kind="zip" if suffix == ".zip" else "xlsx",
        valid_count=len(annotated["questions"]),
        error_count=len(parsed["errors"]),
        duplicate_count=annotated["duplicate_count"],
        errors=parsed["errors"],
    )
    db.commit()  # persist extracted images + legacy content_hash backfills + batch
    detail_warnings = list(parsed.get("detail_warnings") or [])
    warnings = [*pack_warnings, *asset_warnings, *detail_warnings, *parsed["errors"]]
    return {
        "questions": annotated["questions"],
        "warnings": warnings,
        "errors": parsed["errors"],
        "count": len(annotated["questions"]),
        "error_count": len(parsed["errors"]),
        "duplicate_count": annotated["duplicate_count"],
        "importable_count": annotated["importable_count"],
        "source_name": file.filename,
        "assets_rewritten": assets_rewritten,
        "batch_id": batch.id,
        "has_detail_sheets": bool(parsed.get("has_detail_sheets")),
    }




@router.post("")
async def import_questions(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    """Legacy direct Excel import: all-or-nothing write (kept for API compatibility)."""
    if not file.filename or not file.filename.lower().endswith(".xlsx"):
        raise HTTPException(status_code=422, detail="请上传 .xlsx 格式文件")
    content = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="文件不能超过 10 MB")
    parsed = _parse_excel_bytes(content, db, admin=admin)
    if parsed["errors"]:
        raise HTTPException(
            status_code=422,
            detail={"message": "导入校验失败，未写入任何数据", "errors": parsed["errors"]},
        )
    if not parsed["questions"]:
        raise HTTPException(status_code=422, detail="文件中没有可导入的题目")

    try:
        for payload in parsed["questions"]:
            item = dict(payload)
            require_tags(db, item.get("tag_ids") or [])
            persist_question(db, item, admin)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=409, detail="题号冲突，整批导入已取消") from exc
    except Exception:
        db.rollback()
        raise
    return {"created": len(parsed["questions"]), "errors": []}

"""Word/plain-text → unified ParsedDocument (rules-based, no AI)."""

from __future__ import annotations

import re
import secrets
from pathlib import Path

from .paper_import_dto import ParsedDocument, ParsedPaperMeta, ParsedQuestion
from .question_import_parse import (
    SECTION_HEADER,
    SECTION_TYPE_MAP,
    SUBQUESTION_CONTINUATION,
    content_fingerprint,
    expand_inline_options,
    match_question_start,
    parse_question_block,
    resolve_type_name,
    _section_type_from_header,
)

SCORE_INLINE = re.compile(
    r"[（(【\[]\s*(?P<score>\d{1,4})\s*分\s*[）)】\]]|(?:分值|得分|本题)\s*[:：]?\s*(?P<score2>\d{1,4})\s*分?"
)
DURATION_RE = re.compile(r"(?:考试时长|时长|时间)\s*[:：]?\s*(\d{1,4})\s*(?:分钟|分)")
TOTAL_SCORE_RE = re.compile(r"(?:总分|满[分分数])\s*[:：]?\s*(\d{1,4})\s*分?")
COURSE_RE = re.compile(r"(?:课程|科目|学科)\s*[:：]\s*(.+)$")
ANSWER_SECTION_START = re.compile(
    r"^(?:参考答案|标准答案|答案汇总|答案钥匙|答案与解析|参考答案及解析)\s*[:：]?$"
)
ANSWER_ITEM = re.compile(
    r"^\s*(?:第\s*)?(?P<num>\d{1,4})\s*[.、．)）:：]\s*(?P<body>.+)$"
)
ANSWER_RANGE = re.compile(
    r"^\s*(?P<a>\d{1,4})\s*[-~～—]\s*(?P<b>\d{1,4})\s*[:：]\s*(?P<body>[A-Ha-h正确错误对错√×TF]+)\s*$"
)


def extract_score(text: str) -> tuple[str, int | None]:
    match = SCORE_INLINE.search(text)
    if not match:
        return text, None
    score = int(match.group("score") or match.group("score2"))
    cleaned = SCORE_INLINE.sub("", text)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned, score


def extract_paper_meta(lines: list[str]) -> ParsedPaperMeta:
    title = None
    duration = None
    total = None
    course = None
    description_parts: list[str] = []
    for index, raw in enumerate(lines[:12]):
        text = re.sub(r"\s+", " ", raw).strip()
        if not text or SECTION_HEADER.match(text) or match_question_start(text):
            if match_question_start(text):
                break
            continue
        if title is None and not re.search(r"姓名|学校|成绩|教室|出题", text) and len(text) <= 80:
            if not TOTAL_SCORE_RE.search(text) and not DURATION_RE.search(text):
                title = text[:255]
                continue
        if duration is None:
            m = DURATION_RE.search(text)
            if m:
                duration = int(m.group(1))
        if total is None:
            m = TOTAL_SCORE_RE.search(text)
            if m:
                total = int(m.group(1))
        if course is None:
            m = COURSE_RE.search(text)
            if m:
                course = m.group(1).strip()[:100]
        if index > 0 and len(description_parts) < 3 and text != title:
            description_parts.append(text)
    return ParsedPaperMeta(
        title=title,
        description="\n".join(description_parts)[:2000] if description_parts else None,
        course=course,
        duration_minutes=duration,
        total_score=total,
    )


def split_answer_section(lines: list[str]) -> tuple[list[str], list[str]]:
    for index, line in enumerate(lines):
        if ANSWER_SECTION_START.match(re.sub(r"\s+", " ", line).strip()):
            return lines[:index], lines[index + 1 :]
    return lines, []


def parse_answer_key(answer_lines: list[str]) -> dict[int, str]:
    mapping: dict[int, str] = {}
    for raw in answer_lines:
        text = re.sub(r"\s+", " ", raw).strip()
        if not text:
            continue
        ranged = ANSWER_RANGE.match(text)
        if ranged:
            start, end = int(ranged.group("a")), int(ranged.group("b"))
            body = ranged.group("body").strip()
            letters = re.findall(r"[A-H]|正确|错误|对|错|√|×|T|F", body, flags=re.IGNORECASE)
            for offset, num in enumerate(range(start, end + 1)):
                if offset < len(letters):
                    mapping[num] = letters[offset]
            continue
        item = ANSWER_ITEM.match(text)
        if item:
            mapping[int(item.group("num"))] = item.group("body").strip()
    return mapping


def compute_parse_status(question: dict) -> str:
    warnings = question.get("warnings") or []
    qtype = question.get("type")
    answer = question.get("answer")
    critical = any(
        any(token in warning for token in ("题干为空", "没有识别到选择题选项", "答案选项不在"))
        for warning in warnings
    )
    missing_answer = any("没有识别到" in warning and "答案" in warning for warning in warnings)
    if qtype == "PROGRAMMING":
        cases = (question.get("programming") or {}).get("test_cases") or []
        if not cases:
            return "needs_review"
    if critical or not (question.get("content") or "").strip():
        return "failed"
    if missing_answer or answer is None or answer == "" or answer == []:
        return "needs_review"
    if warnings:
        return "needs_review"
    return "recognized"


def iter_question_blocks(lines: list[str]) -> list[tuple[str | None, str | None, list[str], str | None]]:
    """Yield (group_name, section_type_label, block_lines, source_number)."""
    blocks: list[tuple[str | None, str | None, list[str], str | None]] = []
    current: list[str] = []
    started = False
    group_name: str | None = None
    section_type: str | None = None
    source_number: str | None = None

    def flush() -> None:
        nonlocal current, source_number
        if not current:
            return
        block = list(current)
        if section_type and not any(line.startswith("题型：") or line.startswith("题型:") for line in block):
            label = next((k for k, v in SECTION_TYPE_MAP.items() if v == section_type), None)
            if label:
                block.insert(0, f"题型：{label}")
        blocks.append((group_name, section_type, block, source_number))
        current = []
        source_number = None

    for raw in lines:
        for text in expand_inline_options(raw):
            text = re.sub(r"\s+", " ", text).strip()
            if not text:
                continue
            header = SECTION_HEADER.match(text)
            if header:
                flush()
                started = False
                group_name = text
                section_type = _section_type_from_header(text)
                continue
            match = match_question_start(text)
            if match:
                remainder = (match.group("body") or "").strip()
                num = match.group("num")
                if started and current and remainder and SUBQUESTION_CONTINUATION.match(remainder):
                    current.append(remainder)
                    continue
                flush()
                source_number = str(int(num) if str(num).isdigit() else num)
                current = [remainder] if remainder else []
                started = True
            elif started:
                current.append(text)
    flush()
    return blocks


def lines_to_parsed_document(
    lines: list[str],
    *,
    source_name: str,
    source_format: str,
    extra_warnings: list[str] | None = None,
) -> ParsedDocument:
    paper = extract_paper_meta(lines)
    body_lines, answer_lines = split_answer_section(lines)
    answer_map = parse_answer_key(answer_lines) if answer_lines else {}
    warnings = list(extra_warnings or [])
    if answer_map:
        warnings.append(f"已从文末答案区识别 {len(answer_map)} 条答案")

    blocks = iter_question_blocks(body_lines)
    questions: list[ParsedQuestion] = []
    unrecognized: list[str] = []

    for index, (group_name, _section_type, block_lines, source_number) in enumerate(blocks, start=1):
        # Apply end-of-doc answer when the block itself has none.
        has_inline_answer = any(
            re.match(r"^\s*(答案|参考答案|正确答案|答)\s*[:：]", line) for line in block_lines
        )
        enriched = list(block_lines)
        key_num = int(source_number) if source_number and str(source_number).isdigit() else index
        if not has_inline_answer and key_num in answer_map:
            enriched.append(f"答案：{answer_map[key_num]}")

        # Score may live on the first stem line.
        score = None
        for i, line in enumerate(enriched):
            cleaned, found = extract_score(line)
            if found is not None:
                score = found
                enriched[i] = cleaned
                break

        parsed = parse_question_block(index, enriched, code_prefix="WRD")
        # Tag hints from [C语言][指针] style markers in the stem (title is a placeholder).
        hints = re.findall(r"[【\[]([^】\]]{1,20})[】\]]", parsed.get("content") or "")
        status = compute_parse_status(parsed)
        raw = "\n".join(block_lines)
        if status == "failed":
            unrecognized.append(raw[:500])

        questions.append(
            ParsedQuestion(
                client_key=f"q-{index}-{secrets.token_hex(2)}",
                source_number=source_number or str(index),
                group_name=group_name,
                question_code=parsed["question_code"],
                type=parsed["type"],
                title=parsed["title"],
                content=parsed["content"] or "待补充题干",
                difficulty=parsed["difficulty"],
                answer=parsed.get("answer"),
                explanation=parsed.get("explanation"),
                score=score or 5,
                tag_ids=[],
                tag_hints=hints,
                programming=parsed.get("programming"),
                content_hash=parsed.get("content_hash")
                or content_fingerprint(
                    question_type=parsed["type"],
                    title=parsed["title"],
                    content=parsed["content"],
                    answer=parsed.get("answer"),
                ),
                parse_status=status,  # type: ignore[arg-type]
                warnings=list(parsed.get("warnings") or []),
                raw_text=raw,
                selected=status != "failed",
            )
        )

    if not questions:
        preview = " / ".join(re.sub(r"\s+", " ", line).strip() for line in lines if line.strip())[:180]
        raise ValueError(
            f"文档中没有识别到题目。请使用“1. 题干”或“第1题：题干”格式。已提取文本示例：{preview or '（空）'}"
        )

    if paper.title is None:
        paper.title = Path(source_name).stem[:255] or "导入试卷"

    return ParsedDocument(
        source_name=source_name,
        source_format=source_format,
        paper=paper,
        questions=questions,
        warnings=warnings,
        unrecognized_blocks=unrecognized[:50],
        duplicate_count=0,
        importable_count=len([q for q in questions if q.selected]),
    )

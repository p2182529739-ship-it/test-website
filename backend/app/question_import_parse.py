"""Shared question-text parsing for docx/txt/pdf/doc imports."""

from __future__ import annotations

import hashlib
import json
import re
import secrets
from typing import Any

# Import leaves title for admins to fill; do not auto-copy the stem into title.
TITLE_PLACEHOLDER = "待补充标题"

DOCX_TYPE_NAMES = {
    "单选": "SINGLE_CHOICE",
    "单项选择": "SINGLE_CHOICE",
    "单选题": "SINGLE_CHOICE",
    "选择题": "SINGLE_CHOICE",
    "多选": "MULTIPLE_CHOICE",
    "多项选择": "MULTIPLE_CHOICE",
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
    "解答题": "SHORT_ANSWER",
    "计算题": "SHORT_ANSWER",
}

# Accept: 1. / 1、 / 1） / 第1题 / （1） / 1[标签] / 1 题干；separator required so "10" alone is not a stem.
QUESTION_START = re.compile(
    r"^\s*(?:第\s*)?(?P<num>\d{1,4}|[０-９]{1,4})\s*"
    r"(?:"
    r"题\s*[:：.、．)）]?\s*"
    r"|[.、．)）:：]\s*"
    r"|(?=[\[【])"
    r"|\s+"
    r")"
    r"(?P<body>\S.*)$"
)
QUESTION_START_BRACKET = re.compile(
    r"^\s*[（(【\[]\s*(?P<num>\d{1,4}|[０-９]{1,4})\s*[）)】\]]\s*(?P<body>\S.*)$"
)
# A. / A、 / A）  or  （A） / (A)
OPTION_LINE = re.compile(
    r"^\s*(?:([A-H])\s*[.、．)）:：]|[（(]\s*([A-H])\s*[)）])\s*(.*)$",
    re.IGNORECASE,
)
INLINE_OPTION_SPLIT = re.compile(r"(?=(?:(?<=\s)|^)([A-H])\s*[.、．)）:：])")
# Chinese papers often write options as （A）foo（B）bar on one line.
INLINE_PAREN_OPTION = re.compile(
    r"(?=(?:(?<=\s)|^|[。．;；])[（(]\s*[A-H]\s*[)）])",
    re.IGNORECASE,
)
HAS_DOT_OPTIONS = re.compile(r"[A-H]\s*[.、．)）:：].+[A-H]\s*[.、．)）:：]", re.IGNORECASE)
HAS_PAREN_OPTIONS = re.compile(
    r"[（(]\s*[A-H]\s*[)）].+[（(]\s*[A-H]\s*[)）]",
    re.IGNORECASE,
)
FULLWIDTH_DIGITS = str.maketrans("０１２３４５６７８９", "0123456789")
SECTION_HEADER = re.compile(
    r"^(?:"
    r"(?P<label>选择题|填空题|判断题|简答题|问答题|程序题|编程题|计算题|解答题|单选题|多选题)|"
    r"[一二三四五六七八九十百千]+[、.．]\s*(?P<label2>选择题|填空题|判断题|简答题|问答题|程序题|编程题|单选题|多选题|解答题|计算题)"
    r"|第[一二三四五六七八九十百千0-9]+部分\s*[:：]?\s*(?P<label3>选择题|填空题|判断题|简答题|问答题|程序题|编程题|单选题|多选题)?"
    r")$"
)
SECTION_TYPE_MAP = {
    "选择题": "SINGLE_CHOICE",
    "单选题": "SINGLE_CHOICE",
    "多选题": "MULTIPLE_CHOICE",
    "判断题": "TRUE_FALSE",
    "填空题": "FILL_BLANK",
    "简答题": "SHORT_ANSWER",
    "问答题": "SHORT_ANSWER",
    "解答题": "SHORT_ANSWER",
    "计算题": "SHORT_ANSWER",
    "程序题": "PROGRAMMING",
    "编程题": "PROGRAMMING",
}
SUBQUESTION_CONTINUATION = re.compile(r"^(其中|请问|并且|且|另外|此外|具体来说)")
MARKER_LINE = re.compile(
    r"^\s*(答案|参考答案|正确答案|解析|答案解析|难度|题型|标签|"
    r"输入|输出|样例输入|样例输出|时间限制|内存限制|允许语言|答)\s*[:：]\s*(.*)$"
)
INLINE_TYPE = re.compile(
    r"[（(]\s*(单选题|多选题|判断题|填空题|编程题|问答题|简答题|单选|多选|判断|填空|编程|问答|简答)\s*[)）]"
)
PROGRAMMING_HINT = re.compile(
    r"编程题|程序设计|编写程序|编写代码|代码题|算法题|输入输出|"
    r"时间复杂度|空间复杂度|链表|二叉树|动态规划|排序算法"
)
CODE_HINTS = (
    re.compile(r"#include\s*<|\bstruct\s+[A-Za-z_]\w*|\bclass\s+[A-Za-z_]\w*"),
    re.compile(r"\b(?:def|return|public|private|static|void|int|Node)\b|->|::|\{\s*\}"),
)
TRUE_FALSE_ANSWERS = {
    "正确",
    "错误",
    "对",
    "错",
    "是",
    "否",
    "√",
    "×",
    "T",
    "F",
    "TRUE",
    "FALSE",
}


def looks_like_code(text: str) -> bool:
    return sum(bool(pattern.search(text)) for pattern in CODE_HINTS) >= 2


def normalize_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip())


def content_fingerprint(
    *,
    question_type: str,
    title: str,
    content: str,
    answer: Any,
) -> str:
    """Stable hash for exact-duplicate detection."""
    payload = {
        "type": question_type,
        "title": normalize_whitespace(title).casefold(),
        "content": normalize_whitespace(content).casefold(),
        "answer": answer,
    }
    raw = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def resolve_type_name(value: str | None) -> str | None:
    if not value:
        return None
    text = value.strip()
    return (
        DOCX_TYPE_NAMES.get(text)
        or DOCX_TYPE_NAMES.get(text.replace("题", "") + "题")
        or DOCX_TYPE_NAMES.get(text.replace("题", ""))
    )


def _difficulty(value: str | None) -> str:
    normalized = (value or "").strip().lower()
    return {
        "简单": "EASY",
        "易": "EASY",
        "easy": "EASY",
        "低": "EASY",
        "中等": "MEDIUM",
        "中": "MEDIUM",
        "medium": "MEDIUM",
        "一般": "MEDIUM",
        "困难": "HARD",
        "难": "HARD",
        "hard": "HARD",
        "高": "HARD",
    }.get(normalized, "MEDIUM")


def _to_ascii_digits(value: str) -> str:
    return value.translate(FULLWIDTH_DIGITS)


def match_question_start(text: str) -> re.Match[str] | None:
    cleaned = re.sub(r"\s+", " ", text).strip()
    if not cleaned:
        return None
    match = QUESTION_START.match(cleaned) or QUESTION_START_BRACKET.match(cleaned)
    if not match:
        return None
    body = (match.group("body") or "").strip()
    num = _to_ascii_digits(match.group("num"))
    if not body or not num.isdigit():
        return None
    # Reject "2024 年报" style false positives.
    if len(num) >= 4 and not any(
        token in body for token in ("以下", "下列", "哪个", "哪些", "正确", "错误", "[", "【", "？", "?")
    ):
        return None
    return match


def option_key_and_text(match: re.Match[str]) -> tuple[str, str]:
    key = (match.group(1) or match.group(2) or "").upper()
    return key, (match.group(3) or "").strip()


def expand_inline_options(line: str) -> list[str]:
    """Split 'A. foo B. bar' or '（A）foo（B）bar' into separate option lines when possible."""
    text = re.sub(r"\s+", " ", line).strip()
    if not text:
        return []

    if HAS_PAREN_OPTIONS.search(text):
        # Keep leading stem, then each （A）… chunk as its own line.
        parts = [part.strip() for part in INLINE_PAREN_OPTION.split(text) if part.strip()]
        if len(parts) > 1:
            stem_prefix: list[str] = []
            option_parts: list[str] = []
            for part in parts:
                if OPTION_LINE.match(part):
                    option_parts.append(part)
                elif not option_parts:
                    stem_prefix.append(part)
                else:
                    # Trailing noise after options — append to last option text.
                    option_parts[-1] = f"{option_parts[-1]} {part}".strip()
            if len(option_parts) >= 2 and all(OPTION_LINE.match(part) for part in option_parts):
                return ([ " ".join(stem_prefix).strip() ] if stem_prefix else []) + option_parts

    if not HAS_DOT_OPTIONS.search(text):
        return [text]
    parts = [part.strip() for part in re.split(r"(?=\b[A-H]\s*[.、．)）:：])", text) if part.strip()]
    if len(parts) <= 1:
        # Chinese papers often omit the word-boundary before A/B/C.
        parts = [part.strip() for part in re.split(r"(?=[A-H]\s*[.、．)）:：])", text) if part.strip()]
    if len(parts) > 1 and all(OPTION_LINE.match(part) for part in parts):
        return parts
    return [text]


def _section_type_from_header(text: str) -> str | None:
    match = SECTION_HEADER.match(text)
    if not match:
        return None
    groups = match.groupdict()
    label = groups.get("label") or groups.get("label2") or groups.get("label3")
    if label:
        return SECTION_TYPE_MAP.get(label)
    # Fallback: header like「选择题」already mapped via label; bare「一、」has no type.
    return SECTION_TYPE_MAP.get(text.strip())


def split_question_groups(lines: list[str]) -> list[list[str]]:
    """Split lines into per-question blocks. Requires numbered stems."""
    groups: list[list[str]] = []
    current: list[str] = []
    started = False
    section_type: str | None = None

    def flush() -> None:
        nonlocal current
        if not current:
            return
        block = list(current)
        if section_type and not any(line.startswith("题型：") or line.startswith("题型:") for line in block):
            # Soft default from section header; parse_question_block still allows options to override.
            block.insert(0, f"题型：{next((k for k, v in SECTION_TYPE_MAP.items() if v == section_type), section_type)}")
        groups.append(block)
        current = []

    for raw in lines:
        for text in expand_inline_options(raw):
            text = re.sub(r"\s+", " ", text).strip()
            if not text:
                continue
            header_type = _section_type_from_header(text)
            if SECTION_HEADER.match(text):
                flush()
                started = False
                if header_type:
                    section_type = header_type
                continue
            match = match_question_start(text)
            if match:
                remainder = (match.group("body") or "").strip()
                # Keep "1. 其中……" as a continuation of the previous stem.
                if (
                    started
                    and current
                    and remainder
                    and SUBQUESTION_CONTINUATION.match(remainder)
                ):
                    current.append(remainder)
                    continue
                flush()
                current = [remainder] if remainder else []
                started = True
            elif started:
                current.append(text)
    flush()
    return groups


def infer_question_type(
    *,
    title: str,
    options: list[tuple[str, str]],
    answer_text: str,
    programming_lines: list[str],
    code_blob: str,
    explicit_type: str | None,
) -> tuple[str, list[str]]:
    warnings: list[str] = []
    answer_keys = re.findall(r"[A-H]", answer_text.upper())
    # Choice options always win, even if a section header said“编程题/简答题”.
    if options:
        if explicit_type in {"SINGLE_CHOICE", "MULTIPLE_CHOICE"}:
            if explicit_type == "MULTIPLE_CHOICE" or len(answer_keys) > 1:
                return "MULTIPLE_CHOICE", warnings
            return "SINGLE_CHOICE", warnings
        if len(answer_keys) > 1:
            warnings.append("根据多选答案推断为多选题")
            return "MULTIPLE_CHOICE", warnings
        warnings.append("根据选项推断为单选题")
        return "SINGLE_CHOICE", warnings
    if explicit_type:
        return explicit_type, warnings
    if PROGRAMMING_HINT.search(title) or programming_lines or looks_like_code(code_blob):
        return "PROGRAMMING", warnings
    if answer_text.strip().upper() in TRUE_FALSE_ANSWERS or answer_text.strip() in TRUE_FALSE_ANSWERS:
        return "TRUE_FALSE", warnings
    if "简答" in title or "问答" in title or "论述" in title:
        return "SHORT_ANSWER", warnings
    warnings.append("无法可靠判断题型，已按填空题处理，请确认")
    return "FILL_BLANK", warnings


def parse_question_block(index: int, lines: list[str], *, code_prefix: str = "IMP") -> dict:
    warnings: list[str] = []
    qtype = None
    explicit_difficulty = None
    stem_parts: list[str] = []
    options: list[tuple[str, str]] = []
    answer_text = ""
    explanation_parts: list[str] = []
    section = "stem"
    programming_lines: list[str] = []
    programming_samples: dict[str, str] = {}
    code_lines: list[str] = []

    for line in lines:
        inline = INLINE_TYPE.search(line)
        if inline and qtype is None:
            qtype = resolve_type_name(inline.group(1))
            line = INLINE_TYPE.sub("", line).strip()
            if not line:
                continue

        marker = MARKER_LINE.match(line)
        if marker:
            label, value = marker.group(1), marker.group(2).strip()
            if label == "题型":
                qtype = resolve_type_name(value)
                if qtype is None:
                    warnings.append(f"无法识别题型：{value}")
            elif label in {"答案", "参考答案", "正确答案"}:
                answer_text = value
                section = "after_answer"
            elif label in {"解析", "答案解析"}:
                explanation_parts.append(value)
                section = "explanation"
            elif label == "难度":
                explicit_difficulty = value
            elif label == "标签" and value:
                warnings.append("识别到标签文本，请在预览中选择系统标签")
            elif label in {
                "输入",
                "输出",
                "样例输入",
                "样例输出",
                "时间限制",
                "内存限制",
                "允许语言",
            }:
                programming_lines.append(f"{label}：{value}".rstrip("："))
                if label in {"样例输入", "样例输出"} and value:
                    programming_samples[label] = value
                section = "stem"
            continue

        option = OPTION_LINE.match(line)
        if option and section in {"stem", "after_answer"}:
            # Options after answer marker still belong to choices.
            key, text = option_key_and_text(option)
            if key:
                options.append((key, text))
            section = "stem"
            continue
        if section == "explanation":
            explanation_parts.append(line)
        elif section == "stem":
            # One more pass: stem line may still embed （A）（B） options.
            expanded = expand_inline_options(line)
            if len(expanded) > 1:
                for piece in expanded:
                    opt = OPTION_LINE.match(piece)
                    if opt:
                        key, text = option_key_and_text(opt)
                        if key:
                            options.append((key, text))
                    elif piece.strip():
                        stem_parts.append(piece.strip())
            else:
                stem_parts.append(line)
        elif section == "after_answer" and line:
            code_lines.append(line)

    stem = "\n".join(part for part in stem_parts if part).strip()
    combined_code = "\n".join(code_lines)

    # Answer-key papers often fill the blank as 正确的是（B） without a 答案： line.
    if not answer_text.strip() and options:
        filled = re.findall(r"[（(]\s*([A-H])\s*[)）]", stem, re.IGNORECASE)
        if len(filled) == 1:
            answer_text = filled[0].upper()
            stem = re.sub(
                r"[（(]\s*[A-H]\s*[)）]",
                "（  ）",
                stem,
                count=1,
                flags=re.IGNORECASE,
            ).strip()
    for sample_line in lines:
        sample_match = re.match(r"^\s*(样例输入|样例输出)\s*[:：]\s*(.*)$", sample_line)
        if sample_match and sample_match.group(2).strip():
            programming_samples[sample_match.group(1)] = sample_match.group(2).strip()

    qtype, infer_warnings = infer_question_type(
        title=stem,
        options=options,
        answer_text=answer_text,
        programming_lines=programming_lines,
        code_blob=combined_code,
        explicit_type=qtype,
    )
    warnings.extend(infer_warnings)

    # If multiple distinct answer keys and options exist, prefer multiple choice.
    answer_keys = list(dict.fromkeys(re.findall(r"[A-H]", answer_text.upper())))
    if qtype == "SINGLE_CHOICE" and len(answer_keys) > 1:
        qtype = "MULTIPLE_CHOICE"
        warnings.append("答案含多个选项，已调整为多选题")

    parsed_answer: object = None
    programming = None
    option_text = "\n".join(f"{key}. {text}" for key, text in options)

    if qtype in {"SINGLE_CHOICE", "MULTIPLE_CHOICE"}:
        if not options:
            warnings.append("没有识别到选择题选项")
        if qtype == "MULTIPLE_CHOICE":
            parsed_answer = answer_keys
        else:
            parsed_answer = answer_keys[0] if answer_keys else None
        if parsed_answer is None or (isinstance(parsed_answer, list) and not parsed_answer):
            warnings.append("没有识别到正确答案")
        elif options:
            option_keys = {item[0] for item in options}
            check_keys = parsed_answer if isinstance(parsed_answer, list) else [parsed_answer]
            if any(key not in option_keys for key in check_keys):
                warnings.append("答案选项不在已识别的选项列表中")
    elif qtype == "TRUE_FALSE":
        normalized = answer_text.strip().lower()
        if normalized in {"正确", "对", "是", "√", "t", "true", "1"}:
            parsed_answer = True
        elif normalized in {"错误", "错", "否", "×", "f", "false", "0"}:
            parsed_answer = False
        else:
            warnings.append("判断题答案格式无法识别")
    elif qtype == "FILL_BLANK":
        parsed_answer = answer_text.strip() or None
        if parsed_answer is None:
            warnings.append("没有识别到填空题答案")
    elif qtype == "SHORT_ANSWER":
        parsed_answer = answer_text.strip() or None
        if parsed_answer is None:
            warnings.append("没有识别到问答题参考答案")
    elif qtype == "PROGRAMMING":
        programming = {
            "allowed_languages": ["c", "cpp"],
            "time_limit_ms": 2000,
            "memory_limit_kb": 131072,
            "test_cases": [],
        }
        if programming_samples.get("样例输入") and programming_samples.get("样例输出"):
            programming["test_cases"].append(
                {
                    "input_data": programming_samples["样例输入"],
                    "expected_output": programming_samples["样例输出"],
                    "is_public": True,
                    "score": 1,
                }
            )
        if not programming["test_cases"]:
            warnings.append("请至少补充一组测试用例")

    if not stem:
        warnings.append("题干为空")

    content = stem
    if option_text:
        content = f"{stem}\n{option_text}".strip()
    if qtype == "PROGRAMMING":
        programming_body = "\n".join(programming_lines + code_lines)
        if programming_body:
            content = f"{content}\n{programming_body}".strip()

    # Title is not auto-derived from the stem (accuracy too low); admins fill it before commit.
    warnings.append("标题待补充，入库前请管理员填写")

    fingerprint = content_fingerprint(
        question_type=qtype,
        title=TITLE_PLACEHOLDER,
        content=content or "待补充题干",
        answer=parsed_answer,
    )
    return {
        "question_code": f"{code_prefix}-{index:04d}-{secrets.token_hex(3).upper()}",
        "type": qtype,
        "title": TITLE_PLACEHOLDER,
        "content": content or "待补充题干",
        "difficulty": _difficulty(explicit_difficulty),
        "answer": parsed_answer,
        "explanation": "\n".join(explanation_parts).strip() or None,
        "tag_ids": [],
        "programming": programming,
        "warnings": warnings,
        "content_hash": fingerprint,
        "is_duplicate": False,
        "duplicate_of_id": None,
        "duplicate_of_code": None,
    }


def parse_plain_lines(lines: list[str], *, source_label: str = "文档") -> dict:
    cleaned = [re.sub(r"\s+", " ", line).strip() for line in lines]
    cleaned = [line for line in cleaned if line]
    groups = split_question_groups(cleaned)
    if not groups:
        preview = " / ".join(cleaned[:3]) if cleaned else "（未提取到任何文本）"
        raise ValueError(
            f"{source_label}中没有识别到题目。请使用“1. 题干”或“第1题：题干”格式。"
            f"已提取文本示例：{preview[:180]}"
        )
    questions = [parse_question_block(index, group) for index, group in enumerate(groups, start=1)]
    return {"questions": questions, "warnings": [], "count": len(questions)}

"""Excel template for paper/exam import (same typed sheets + tag dropdowns as bank)."""

from __future__ import annotations

from io import BytesIO

from openpyxl import load_workbook
from openpyxl.utils import get_column_letter

from .question_import import HELPER_HEADER_LABELS, TYPE_SHEET_ORDER, template_file

PAPER_META_SHEET = "试卷信息"
SCORE_HEADER = "分值"


def _rewrite_guide(workbook) -> None:
    if "填写说明" not in workbook.sheetnames:
        return
    guide = workbook["填写说明"]
    guide.delete_rows(1, guide.max_row)
    for line in [
        "Excel 试卷导入说明（与题库模板相同的按题型分表 + 标签下拉）",
        "1. 先填写「试卷信息」：试卷名称、考试时长（分钟）、课程、总分、说明。",
        "2. 各题型表与题库导入一致：单选题 / 多选题 / 判断题 / 填空题 / 编程题 / 问答题；只填需要的表。",
        "3. 标签请用「一级标签 / 二级标签」下拉选择（来自当前组织标签树），准确率高于 Word 文本识别。",
        "4. 「分值」列为本题在试卷中的分值；不填则默认 5 分。",
        "5. 选择题选项写在「选项A～F」；判断题答案选「正确/错误」；编程题写完整可运行程序。",
        "6. 「题干图片」列可插入单元格内图片；亦可 ZIP（xlsx + assets/）。",
        "7. 导入后进入校对预览，确认后写入题库并创建草稿考试；发布且学生交卷后可「试卷练习」。",
        "8. 仍可用 Word/PDF 导入试卷，但标签需在预览里手选；推荐优先使用本 Excel 模板。",
    ]:
        guide.append([line])
    guide.column_dimensions["A"].width = 108


def _ensure_paper_meta_sheet(workbook) -> None:
    if PAPER_META_SHEET in workbook.sheetnames:
        ws = workbook[PAPER_META_SHEET]
        workbook.remove(ws)
    ws = workbook.create_sheet(PAPER_META_SHEET, 0)
    rows = [
        ("字段", "值"),
        ("试卷名称", "期末考试样卷"),
        ("考试时长分钟", 90),
        ("课程", "C语言程序设计"),
        ("总分", 100),
        ("说明", "由 Excel 试卷模板导入的草稿考试"),
    ]
    for row in rows:
        ws.append(list(row))
    ws.column_dimensions["A"].width = 18
    ws.column_dimensions["B"].width = 48


def _header_index(headers: list, name: str) -> int | None:
    target = name.strip()
    for index, header in enumerate(headers, start=1):
        if str(header or "").strip() == target:
            return index
    return None


def _helper_index(headers: list) -> int | None:
    for index, header in enumerate(headers, start=1):
        text = str(header or "").strip()
        if text in HELPER_HEADER_LABELS or "联动" in text:
            return index
    return None


def _repair_tag_cascade_after_score_insert(ws) -> None:
    """openpyxl insert_cols does not rewrite DataValidation formula1 / hidden flags."""
    headers = [cell.value for cell in ws[1]]
    l1_idx = _header_index(headers, "一级标签")
    l2_idx = _header_index(headers, "二级标签")
    helper_idx = _helper_index(headers)
    score_idx = _header_index(headers, SCORE_HEADER)
    if not l1_idx or not l2_idx or not helper_idx:
        return

    l1_col = get_column_letter(l1_idx)
    l2_col = get_column_letter(l2_idx)
    helper_col = get_column_letter(helper_idx)

    if score_idx:
        score_letter = get_column_letter(score_idx)
        ws.column_dimensions[score_letter].hidden = False
        if not ws.column_dimensions[score_letter].width:
            ws.column_dimensions[score_letter].width = 8

    ws.column_dimensions[helper_col].hidden = True
    for row in range(2, 2002):
        ws.cell(
            row=row,
            column=helper_idx,
            value=f'=IFERROR(VLOOKUP({l1_col}{row},标签映射!$A:$B,2,FALSE),"")',
        )

    l2_prefix = f"{l2_col}"
    for dv in ws.data_validations.dataValidation:
        refs = str(dv.sqref or "")
        if not refs:
            continue
        touches_l2 = any(
            part.split(":")[0].rstrip("0123456789") == l2_prefix
            for part in refs.replace(",", " ").split()
        )
        if touches_l2 and "INDIRECT" in str(dv.formula1 or "").upper():
            dv.formula1 = f"=INDIRECT({helper_col}2)"


def _insert_score_column(ws) -> None:
    headers = [cell.value for cell in ws[1]]
    if SCORE_HEADER in headers:
        _repair_tag_cascade_after_score_insert(ws)
        return
    insert_at = len(headers) + 1
    for index, header in enumerate(headers, start=1):
        text = str(header or "").strip()
        if text in HELPER_HEADER_LABELS or "联动" in text:
            insert_at = index
            break
        if text == "二级标签":
            insert_at = index + 1
    ws.insert_cols(insert_at)
    ws.cell(1, insert_at, SCORE_HEADER)
    if ws.max_row >= 2 and any(
        ws.cell(2, col).value not in (None, "") for col in range(1, ws.max_column + 1)
    ):
        ws.cell(2, insert_at, 5)
    ws.column_dimensions[get_column_letter(insert_at)].width = 8
    _repair_tag_cascade_after_score_insert(ws)


def build_exam_excel_template(
    *,
    tag_paths: list[str] | None = None,
    tag_tree: list[tuple[str, list[str]]] | None = None,
) -> BytesIO:
    """Bank-style Excel workbook plus paper meta sheet and per-question score."""
    base = template_file(tag_paths=tag_paths, tag_tree=tag_tree)
    workbook = load_workbook(base)
    _rewrite_guide(workbook)
    _ensure_paper_meta_sheet(workbook)
    for name in TYPE_SHEET_ORDER:
        if name in workbook.sheetnames:
            _insert_score_column(workbook[name])
    workbook.active = workbook[PAPER_META_SHEET]
    output = BytesIO()
    workbook.save(output)
    output.seek(0)
    return output


# Back-compat alias used by older imports/tests.
def build_word_import_template() -> BytesIO:
    return build_exam_excel_template()

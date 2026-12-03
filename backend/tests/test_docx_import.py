from io import BytesIO

from docx import Document
from fastapi import HTTPException

from app.question_import import parse_docx, parse_txt
from app.question_import_parse import content_fingerprint, parse_plain_lines


def make_docx(*paragraphs: str) -> bytes:
    document = Document()
    for paragraph in paragraphs:
        document.add_paragraph(paragraph)
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def test_parse_docx_choice_and_true_false_questions():
    result = parse_docx(make_docx(
        "第1题：Python 中哪个类型表示整数？",
        "A. int", "B. str", "题型：单选题", "答案：A", "解析：int 用于整数。",
        "2. 下列说法是否正确",
        "题型：判断题", "答案：正确",
    ))

    assert len(result["questions"]) == 2
    choice, true_false = result["questions"]
    assert choice["type"] == "SINGLE_CHOICE"
    assert choice["answer"] == "A"
    assert "A. int" in choice["content"]
    assert choice["explanation"] == "int 用于整数。"
    assert choice["content_hash"]
    assert true_false["type"] == "TRUE_FALSE"
    assert true_false["answer"] is True


def test_parse_docx_infers_multiple_choice_from_answers():
    result = parse_docx(make_docx(
        "1. 下列哪些是整数类型",
        "A. int", "B. float", "C. long",
        "答案：A,C",
    ))
    question = result["questions"][0]
    assert question["type"] == "MULTIPLE_CHOICE"
    assert question["answer"] == ["A", "C"]


def test_parse_docx_reports_missing_answer_and_non_paragraph_content():
    document = Document()
    document.add_paragraph("1. 1 + 1 等于多少")
    table = document.add_table(rows=1, cols=1)
    table.cell(0, 0).text = "表格内容"
    output = BytesIO()
    document.save(output)

    result = parse_docx(output.getvalue())
    assert any("表格" in warning for warning in result["warnings"])
    assert any("答案" in warning for warning in result["questions"][0]["warnings"])


def test_parse_docx_rejects_unstructured_document():
    try:
        parse_docx(make_docx("没有题号的正文"))
    except HTTPException as exc:
        assert exc.status_code == 422
    else:
        raise AssertionError("Expected unstructured document to be rejected")


def test_parse_docx_recognizes_linked_list_programming_question_and_keeps_code():
    result = parse_docx(make_docx(
        "1. 删除排序链表中的重复元素",
        "给定一个已排序的链表，删除所有重复的元素。",
        "答案：",
        "struct Node* deleteDuplicates(struct Node* head) {",
        "  struct Node* current = head;",
        "  return head;",
        "}",
        "样例输入：1->1->2",
        "样例输出：1->2",
    ))

    question = result["questions"][0]
    assert question["type"] == "PROGRAMMING"
    assert "python3" in question["programming"]["allowed_languages"]
    assert "c" in question["programming"]["allowed_languages"]
    assert "struct Node* deleteDuplicates" in question["content"]
    assert "样例输入：1->1->2" in question["content"]
    assert question["programming"]["test_cases"] == [{
        "input_data": "1->1->2",
        "expected_output": "1->2",
        "is_public": True,
        "score": 1,
    }]


def test_parse_docx_respects_explicit_programming_type():
    question = parse_docx(make_docx(
        "第1题：实现两个整数相加",
        "题型：编程题",
        "输入：两个整数 a 和 b",
        "输出：a + b",
    ))["questions"][0]

    assert question["type"] == "PROGRAMMING"
    assert "输入：两个整数 a 和 b" in question["content"]
    assert "输出：a + b" in question["content"]


def test_parse_txt_and_inline_type_marker():
    text = "\n".join([
        "1. （单选题）下列哪个是质数？",
        "A. 4",
        "B. 5",
        "答案：B",
        "2. （简答题）请简述进程与线程的区别。",
        "答案：进程有独立地址空间，线程共享。",
    ]).encode("utf-8")
    result = parse_txt(text)
    assert result["questions"][0]["type"] == "SINGLE_CHOICE"
    assert result["questions"][0]["answer"] == "B"
    assert result["questions"][1]["type"] == "SHORT_ANSWER"


def test_content_fingerprint_is_stable():
    first = content_fingerprint(
        question_type="SINGLE_CHOICE",
        title="标题",
        content="题干\nA. 1",
        answer="A",
    )
    second = content_fingerprint(
        question_type="SINGLE_CHOICE",
        title="  标题 ",
        content="题干  A. 1",
        answer="A",
    )
    assert first == second


def test_parse_plain_lines_rejects_empty():
    try:
        parse_plain_lines(["没有题号"])
    except ValueError:
        return
    raise AssertionError("expected ValueError")


def test_parse_real_yueqian_exam_paper():
    from pathlib import Path

    path = Path(__file__).resolve().parents[2] / "1粤嵌综合测试卷一.docx"
    if not path.is_file():
        return
    result = parse_docx(path.read_bytes())
    assert result["count"] >= 10
    choice_types = {q["type"] for q in result["questions"][:10]}
    assert choice_types == {"SINGLE_CHOICE"}
    assert any(q["type"] in {"SHORT_ANSWER", "PROGRAMMING", "FILL_BLANK"} for q in result["questions"][10:])


def test_section_header_sets_short_answer_type():
    result = parse_plain_lines([
        "简答题",
        "1. 请简述进程与线程的区别",
        "答案：进程有独立地址空间",
        "程序题",
        "2. 写一个函数计算比特位为1的个数",
        "样例输入：7",
        "样例输出：3",
    ])
    assert result["questions"][0]["type"] == "SHORT_ANSWER"
    assert result["questions"][1]["type"] == "PROGRAMMING"

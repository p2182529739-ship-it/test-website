"""Word paper import: unified DTO parse + bank/exam commit."""

from io import BytesIO
from pathlib import Path

from docx import Document
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.exam_models import Exam, ExamQuestion
from app.models import User
from app.org_models import Organization
from app.paper_import_parse import lines_to_parsed_document
from app.paper_import_routes import router
from app.question_models import Question
from app.security import require_admin


def make_docx(*paragraphs: str) -> bytes:
    document = Document()
    for paragraph in paragraphs:
        document.add_paragraph(paragraph)
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def test_lines_to_parsed_document_extracts_meta_groups_and_answers():
    lines = [
        "期末测试卷",
        "总分：50分",
        "考试时长：90分钟",
        "课程：C语言",
        "一、单选题",
        "1. 以下哪个是整型？（5分）",
        "A. float",
        "B. int",
        "C. char",
        "2. Linux 查看目录的命令是？",
        "A. cd",
        "B. pwd",
        "参考答案",
        "1. B",
        "2. B",
    ]
    doc = lines_to_parsed_document(lines, source_name="demo.docx", source_format="docx")
    assert doc.paper.title == "期末测试卷"
    assert doc.paper.total_score == 50
    assert doc.paper.duration_minutes == 90
    assert doc.paper.course == "C语言"
    assert len(doc.questions) == 2
    assert doc.questions[0].score == 5
    assert doc.questions[0].answer == "B"
    assert doc.questions[1].answer == "B"
    assert doc.questions[0].group_name == "一、单选题"


def test_yueqian_sample_parses_when_present():
    path = Path(__file__).resolve().parents[2] / "1粤嵌综合测试卷一.docx"
    if not path.is_file():
        return
    from app.question_import import extract_docx_lines

    lines, warnings = extract_docx_lines(path.read_bytes())
    doc = lines_to_parsed_document(
        lines, source_name=path.name, source_format="docx", extra_warnings=warnings
    )
    assert len(doc.questions) >= 10
    assert doc.paper.title


def _client():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        db.add(Organization(id=1, name="默认组织"))
        db.flush()
        admin = User(
            username="paperadmin",
            email="paperadmin@example.com",
            password_hash="x",
            role="admin",
            org_id=1,
        )
        db.add(admin)
        db.commit()
        db.refresh(admin)
        admin_id = admin.id

    app = FastAPI()
    app.include_router(router)

    def override_db():
        with TestingSession() as db:
            yield db

    def override_admin():
        with TestingSession() as db:
            return db.get(User, admin_id)

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[require_admin] = override_admin
    return TestClient(app), TestingSession, engine


def test_word_preview_and_commit_bank_and_exam():
    client, TestingSession, engine = _client()
    content = make_docx(
        "导入样卷",
        "总分：20分",
        "一、单选题",
        "1. 1+1等于多少",
        "A. 1",
        "B. 2",
        "答案：B",
        "解析：基础算术",
    )
    preview = client.post(
        "/import/word/preview",
        files={
            "file": (
                "sample.docx",
                content,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["paper"]["title"]
    assert len(body["questions"]) >= 1
    question = body["questions"][0]
    question["selected"] = True
    question["answer"] = "B"
    question["title"] = "导入单选题"

    bank = client.post(
        "/import/word/commit-bank",
        json={
            "source_name": "sample.docx",
            "duplicate_strategy": "import_all",
            "questions": [question],
        },
    )
    assert bank.status_code == 200, bank.text
    assert bank.json()["created"] == 1

    # Fresh question codes for exam path
    preview2 = client.post(
        "/import/word/preview",
        files={
            "file": (
                "sample2.docx",
                content,
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    q2 = preview2.json()["questions"][0]
    q2["selected"] = True
    q2["answer"] = "B"
    q2["title"] = "导入单选题"
    q2["force_import"] = True

    exam = client.post(
        "/import/word/commit-exam",
        json={
            "source_name": "sample2.docx",
            "duplicate_strategy": "import_all",
            "sync_to_bank": True,
            "paper": {
                "title": "草稿考试A",
                "description": None,
                "course": "C语言",
                "duration_minutes": 45,
                "total_score": 20,
            },
            "questions": [q2],
        },
    )
    assert exam.status_code == 200, exam.text
    data = exam.json()
    assert data["exam_id"] > 0
    assert data["linked"] == 1
    with TestingSession() as db:
        assert db.get(Exam, data["exam_id"]).status == "DRAFT"
        assert db.scalar(select(func.count()).select_from(ExamQuestion)) >= 1
        assert db.scalar(select(func.count()).select_from(Question)) >= 2

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_import_limits_endpoint():
    client, _session, engine = _client()
    response = client.get("/import/word/limits")
    assert response.status_code == 200
    assert "max_upload_bytes" in response.json()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_paper_excel_template_download():
    client, _session, engine = _client()
    response = client.get("/import/word/template")
    assert response.status_code == 200, response.text
    ctype = response.headers.get("content-type", "").lower()
    assert "spreadsheetml" in ctype or response.content[:2] == b"PK"
    assert len(response.content) > 1000
    assert ".xlsx" in response.headers.get("content-disposition", "").lower()
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_paper_excel_template_tag_cascade_survives_score_column():
    """Inserting 分值 must not leave 二级标签 INDIRECT pointing at the score cell."""
    from openpyxl import load_workbook
    from openpyxl.utils import get_column_letter

    from app.paper_import_template import build_exam_excel_template
    from app.question_import import TYPE_SHEET_ORDER

    tree = [("基础", ["语法", "循环"]), ("算法", ["排序"])]
    workbook = load_workbook(build_exam_excel_template(tag_tree=tree))
    for sheet_name in TYPE_SHEET_ORDER:
        ws = workbook[sheet_name]
        headers = [cell.value for cell in ws[1]]
        l1 = headers.index("一级标签") + 1
        l2 = headers.index("二级标签") + 1
        score = headers.index("分值") + 1
        helper = next(
            i
            for i, h in enumerate(headers, start=1)
            if h and ("联动" in str(h) or str(h).startswith("联动键"))
        )
        assert score == l2 + 1
        assert helper == score + 1
        helper_col = get_column_letter(helper)
        l1_col = get_column_letter(l1)
        l2_col = get_column_letter(l2)
        assert ws.column_dimensions[get_column_letter(score)].hidden is not True
        assert ws.column_dimensions[helper_col].hidden is True
        helper_formula = str(ws.cell(2, helper).value or "")
        assert helper_formula.startswith("=IFERROR(VLOOKUP(")
        assert f"{l1_col}2" in helper_formula
        l2_dv = [
            dv
            for dv in ws.data_validations.dataValidation
            if str(dv.sqref).startswith(l2_col) and "INDIRECT" in str(dv.formula1 or "").upper()
        ]
        assert l2_dv, f"{sheet_name} missing L2 cascade validation"
        assert l2_dv[0].formula1 == f"=INDIRECT({helper_col}2)"
    workbook.close()


def test_paper_excel_template_preview_and_commit_exam():
    from openpyxl import load_workbook

    from app.paper_import_template import PAPER_META_SHEET, build_exam_excel_template

    client, TestingSession, engine = _client()
    buf = build_exam_excel_template()
    workbook = load_workbook(buf)
    assert PAPER_META_SHEET in workbook.sheetnames
    assert "单选题" in workbook.sheetnames
    single = workbook["单选题"]
    headers = [cell.value for cell in single[1]]
    assert "分值" in headers
    assert "一级标签" in headers
    workbook.close()

    upload_bytes = build_exam_excel_template().getvalue()
    preview = client.post(
        "/import/word/preview",
        files={
            "file": (
                "paper.xlsx",
                upload_bytes,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["source_format"] == "xlsx"
    assert body["paper"]["title"]
    assert len(body["questions"]) >= 1
    for question in body["questions"]:
        question["selected"] = True
        if not question.get("title") or question["title"] in {"待补充标题", "示例单选题"}:
            question["title"] = question.get("title") or "样例题"
        question["force_import"] = True

    exam = client.post(
        "/import/word/commit-exam",
        json={
            "source_name": "paper.xlsx",
            "duplicate_strategy": "import_all",
            "sync_to_bank": True,
            "paper": body["paper"],
            "questions": body["questions"],
        },
    )
    assert exam.status_code == 200, exam.text
    data = exam.json()
    assert data["exam_id"] > 0
    assert data["linked"] >= 1
    Base.metadata.drop_all(engine)
    engine.dispose()

from io import BytesIO
import json
from zipfile import ZipFile

from fastapi import FastAPI
from fastapi.testclient import TestClient
from openpyxl import Workbook, load_workbook
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, get_db
from app.models import User
from app.org_models import Organization
from app.question_import import (
    CHINESE_HEADERS,
    HEADERS,
    LEGACY_HEADERS,
    annotate_duplicates,
    normalize_row,
    normalize_tag_path,
    persist_question,
    resolve_import_headers,
    resolve_tag_ids,
    router,
    template_file,
)
from app.question_import_parse import content_fingerprint, parse_plain_lines
from app.question_models import (
    ProgrammingProblem,
    Question,
    QuestionAsset,
    QuestionImportBatch,
    QuestionImportReview,
    QuestionTag,
    Tag,
    TestCase as ProgrammingTestCase,
)
from app.question_routes import set_tag_path
from app.security import current_user, require_admin

_ = Organization  # ensure organizations table is registered on Base.metadata


def make_xlsx(rows):
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Questions"
    sheet.append(LEGACY_HEADERS)
    for row in rows:
        sheet.append(row)
    stream = BytesIO()
    workbook.save(stream)
    stream.seek(0)
    return stream


def test_normalize_tag_path_accepts_slash_variants():
    assert normalize_tag_path("C语言/基础语法") == "C语言 / 基础语法"
    assert normalize_tag_path("C语言 / 基础语法") == "C语言 / 基础语法"


def test_resolve_import_headers_ignores_cascade_helper_column():
    from app.question_import import CHOICE_SHEET_HEADERS, CHOICE_SHEET_HEADERS_ZH, resolve_type_sheet_headers

    assert resolve_import_headers(CHINESE_HEADERS) == HEADERS
    with_helper = [*CHINESE_HEADERS, "联动键（勿改）"]
    assert resolve_import_headers(with_helper) == HEADERS
    # Official typed-sheet template round-trip
    stream = template_file(tag_tree=[("C语言", ["基础"])])
    workbook = load_workbook(stream, read_only=True, data_only=True)
    sheet = workbook["单选题"]
    headers = [str(value).strip() if value is not None else "" for value in next(sheet.iter_rows(values_only=True))]
    workbook.close()
    assert resolve_type_sheet_headers(headers) == CHOICE_SHEET_HEADERS
    assert resolve_type_sheet_headers([*CHOICE_SHEET_HEADERS_ZH, "联动键（勿改）"]) == CHOICE_SHEET_HEADERS


def test_resolve_tag_ids_by_full_path_and_unique_name():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        db.add(Organization(id=1, name="默认组织"))
        root = Tag(name="C语言", category="knowledge")
        set_tag_path(root, None)
        db.add(root)
        db.flush()
        child = Tag(name="基础语法", category="knowledge")
        set_tag_path(child, root)
        db.add(child)
        db.commit()
        ids, errors = resolve_tag_ids(db, ["C语言/基础语法", "C语言"])
        assert errors == []
        assert set(ids) == {root.id, child.id}
        missing_ids, missing_errors = resolve_tag_ids(db, ["不存在"])
        assert missing_ids == []
        assert any("不存在" in item for item in missing_errors)
    Base.metadata.drop_all(engine)
    engine.dispose()


def test_normalize_multiple_choice_row():
    payload, error = normalize_row(
        ["IMP-1", "MULTIPLE_CHOICE", "Question", "Pick", "MEDIUM", "A,C", None, None, None, None],
        2,
    )
    assert error is None
    assert payload["answer"] == ["A", "C"]
    assert payload["question_code"] == "IMP-1"


def test_normalize_chinese_type_and_cascaded_tags():
    payload, error = normalize_row(
        ["IMP-ZH", "多选题", "中文题", "题干", "中等", "A,C", "解析", "C语言", "基础语法", None],
        2,
    )
    assert error is None
    assert payload["type"] == "MULTIPLE_CHOICE"
    assert payload["difficulty"] == "MEDIUM"
    assert payload["tag_names"] == ["C语言 / 基础语法"]

    # 回退：仅一级
    only_l1, err = normalize_row(
        ["IMP-L1", "单选题", "题", "干", "简单", "A", None, "Python", "", None],
        3,
    )
    assert err is None
    assert only_l1["tag_names"] == ["Python"]


def test_normalize_legacy_flat_tags():
    payload, error = normalize_row(
        ["IMP-LEG", "单选题", "题", "干", "简单", "A", None, "C语言 / 基础；Python", None],
        2,
        header_keys=LEGACY_HEADERS,
    )
    assert error is None
    assert payload["tag_names"] == ["C语言 / 基础", "Python"]


def test_normalize_invalid_row_returns_row_number():
    payload, error = normalize_row(
        ["IMP-2", "SINGLE_CHOICE", "Question", "Pick", "EASY", None, None, None, None, None], 7
    )
    assert payload is None
    assert "第 7 行" in error


def test_normalize_programming_question_configuration():
    payload, error = normalize_row([
        "IMP-P1",
        "编程题",
        "Sum",
        "Sum two integers",
        "中等",
        None,
        None,
        "Python",
        None,
        "C语言；C++",
        "2000",
        "131072",
        "1 2",
        "3",
    ], 3)
    assert error is None
    assert payload["answer"] is None
    assert payload["programming"]["allowed_languages"] == ["c", "cpp"]
    assert payload["programming"]["test_cases"][0]["expected_output"] == "3"
    assert payload["programming"]["test_cases"][0]["is_public"] is True

    # legacy JSON still works
    config = {
        "allowed_languages": ["c"],
        "time_limit_ms": 2000,
        "memory_limit_kb": 131072,
        "test_cases": [{"input_data": "1 2", "expected_output": "3", "is_public": False, "score": 10}],
    }
    legacy, legacy_error = normalize_row(
        ["IMP-P2", "PROGRAMMING", "Sum", "Sum", "MEDIUM", None, None, "Python", json.dumps(config)],
        4,
        header_keys=LEGACY_HEADERS,
    )
    assert legacy_error is None
    assert legacy["programming"]["allowed_languages"] == ["c"]


def test_template_is_valid_xlsx():
    from app.question_import import (
        CHOICE_SHEET_HEADERS_ZH,
        FILL_SHEET_HEADERS_ZH,
        PROGRAMMING_SHEET_HEADERS_ZH,
        SHORT_ANSWER_SHEET_HEADERS_ZH,
        TRUE_FALSE_SHEET_HEADERS_ZH,
        TYPE_SHEET_ORDER,
    )

    tree = [("C语言", ["基础语法", "指针"]), ("Python", [])]
    workbook = load_workbook(template_file(tag_paths=["C语言 / 基础语法"], tag_tree=tree))
    assert workbook.active.title == "填写说明"
    assert "可选标签" in workbook.sheetnames
    for name in TYPE_SHEET_ORDER:
        assert name in workbook.sheetnames
    assert [cell.value for cell in workbook["单选题"][1][:15]] == CHOICE_SHEET_HEADERS_ZH
    assert [cell.value for cell in workbook["判断题"][1][:9]] == TRUE_FALSE_SHEET_HEADERS_ZH
    assert [cell.value for cell in workbook["填空题"][1][:12]] == FILL_SHEET_HEADERS_ZH
    assert [cell.value for cell in workbook["编程题"][1][:13]] == PROGRAMMING_SHEET_HEADERS_ZH
    assert [cell.value for cell in workbook["问答题"][1][:9]] == SHORT_ANSWER_SHEET_HEADERS_ZH
    assert workbook["单选题"].max_row >= 2
    assert "插入图片" in str(workbook["单选题"]["D2"].value or "")
    assert workbook["多选题"]["L2"].value == "A,C"
    assert workbook["判断题"]["F2"].value == "正确"
    assert workbook["填空题"]["F2"].value == "int"
    assert workbook["编程题"]["F2"].value == "C语言"
    assert workbook["问答题"]["F2"].value == "栈后进先出，队列先进先出。"
    assert workbook["可选标签"]["A2"].value == "C语言"
    assert "TagL1_0" in workbook.defined_names
    assert workbook["单选题"].data_validations.dataValidation
    assert "编程用例" in workbook.sheetnames
    assert "问答评分" in workbook.sheetnames
    assert "配图说明" in workbook.sheetnames


def test_import_endpoint_is_admin_only_and_transactional():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        db.add(Organization(id=1, name="默认组织"))
        db.flush()
        admin = User(username="admin", email="admin@example.com", password_hash="test", role="admin", org_id=1)
        student = User(username="student", email="student@example.com", password_hash="test", role="student", org_id=1)
        tag = Tag(name="Python", category="language", full_path="Python", depth=0)
        db.add_all([admin, student, tag])
        db.commit()
        db.refresh(admin)
        db.refresh(student)
        admin_id, student_id = admin.id, student.id

    app = FastAPI()
    app.include_router(router)

    def override_db():
        with TestingSession() as db:
            yield db

    def override_admin():
        with TestingSession() as db:
            return db.get(User, admin_id)

    def override_student():
        with TestingSession() as db:
            return db.get(User, student_id)

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = override_admin
    from app.security import require_admin
    app.dependency_overrides[require_admin] = __import__("app.security", fromlist=["require_admin"]).require_admin
    client = TestClient(app)

    valid_row = ["IMP-OK", "SINGLE_CHOICE", "Question", "A or B", "EASY", "A", None, "Python", None]
    response = client.post("/questions/import", files={"file": ("questions.xlsx", make_xlsx([valid_row]), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    assert response.status_code == 200
    assert response.json()["created"] == 1

    programming = {
        "allowed_languages": ["python"], "time_limit_ms": 2000, "memory_limit_kb": 131072,
        "test_cases": [{"input_data": "1 2", "expected_output": "3", "is_public": False, "score": 10}],
    }
    programming_row = ["IMP-PG", "PROGRAMMING", "Sum", "Sum numbers", "MEDIUM", None, None, "Python", json.dumps(programming)]
    response = client.post("/questions/import", files={"file": ("questions.xlsx", make_xlsx([programming_row]), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    assert response.status_code == 200
    with TestingSession() as db:
        question = db.scalar(select(Question).where(Question.question_code == "IMP-PG"))
        problem = db.scalar(select(ProgrammingProblem).where(ProgrammingProblem.question_id == question.id))
        assert db.scalar(select(func.count()).select_from(ProgrammingTestCase).where(ProgrammingTestCase.programming_problem_id == problem.id)) == 1
        assert db.scalar(select(func.count()).select_from(QuestionTag).where(QuestionTag.question_id == question.id)) == 1

    bad_row = ["IMP-BAD", "SINGLE_CHOICE", "Question", "A or B", "EASY", None, None, "Python", None]
    second_row = list(valid_row)
    second_row[0] = "IMP-SECOND"
    response = client.post("/questions/import", files={"file": ("questions.xlsx", make_xlsx([second_row, bad_row]), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    assert response.status_code == 422
    with TestingSession() as db:
        assert db.scalar(select(func.count()).select_from(Question)) == 2

    app.dependency_overrides[current_user] = override_student
    student_row = list(valid_row)
    student_row[0] = "IMP-STUDENT"
    response = client.post("/questions/import", files={"file": ("questions.xlsx", make_xlsx([student_row]), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    assert response.status_code == 403

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_duplicate_questions_go_to_import_review_queue():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        db.add(Organization(id=1, name="默认组织"))
        db.flush()
        admin = User(username="admin2", email="admin2@example.com", password_hash="test", role="admin", org_id=1)
        db.add(admin)
        db.commit()
        db.refresh(admin)
        admin_id = admin.id
        existing = {
            "question_code": "EXIST-1",
            "type": "SINGLE_CHOICE",
            "title": "重复题",
            "content": "重复题\nA. 1\nB. 2",
            "difficulty": "EASY",
            "answer": "A",
            "explanation": None,
            "tag_ids": [],
            "programming": None,
        }
        persist_question(db, existing, admin)
        db.commit()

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
    client = TestClient(app)

    digest = content_fingerprint(
        question_type="SINGLE_CHOICE",
        title="重复题",
        content="重复题\nA. 1\nB. 2",
        answer="A",
    )
    payload = {
        "source_name": "dup.txt",
        "questions": [
            {
                "question_code": "NEW-OK",
                "type": "TRUE_FALSE",
                "title": "新题",
                "content": "新题内容",
                "difficulty": "EASY",
                "answer": True,
                "explanation": None,
                "tag_ids": [],
                "programming": None,
                "content_hash": content_fingerprint(
                    question_type="TRUE_FALSE",
                    title="新题",
                    content="新题内容",
                    answer=True,
                ),
                "is_duplicate": False,
            },
            {
                "question_code": "DUP-1",
                "type": "SINGLE_CHOICE",
                "title": "重复题",
                "content": "重复题\nA. 1\nB. 2",
                "difficulty": "EASY",
                "answer": "A",
                "explanation": None,
                "tag_ids": [],
                "programming": None,
                "content_hash": digest,
                "is_duplicate": True,
            },
        ],
    }
    response = client.post("/questions/import/docx/commit", json=payload)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["created"] == 1
    assert body["queued_for_review"] == 1

    listed = client.get("/questions/import/reviews")
    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    review_id = listed.json()["items"][0]["id"]

    approved = client.post(f"/questions/import/reviews/{review_id}/approve", json={})
    assert approved.status_code == 200, approved.text
    with TestingSession() as db:
        assert db.scalar(select(func.count()).select_from(Question)) == 3
        review = db.get(QuestionImportReview, review_id)
        assert review.status == "APPROVED"
        assert review.created_question_id is not None

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_duplicate_on_duplicate_update_overwrites_existing():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        db.add(Organization(id=1, name="默认组织"))
        db.flush()
        admin = User(username="admin-upd", email="admin-upd@example.com", password_hash="test", role="admin", org_id=1)
        db.add(admin)
        db.flush()
        existing = {
            "question_code": "UPD-1",
            "type": "SINGLE_CHOICE",
            "title": "旧标题",
            "content": "旧内容\nA. 1\nB. 2",
            "difficulty": "EASY",
            "answer": "A",
            "explanation": "旧解析",
            "tag_ids": [],
            "programming": None,
        }
        question = persist_question(db, existing, admin)
        db.commit()
        admin_id = admin.id
        question_id = question.id
        digest = question.content_hash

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
    client = TestClient(app)

    payload = {
        "source_name": "update.txt",
        "questions": [
            {
                "question_code": "UPD-IMPORT",
                "type": "SINGLE_CHOICE",
                "title": "新标题",
                "content": "旧内容\nA. 1\nB. 2",
                "difficulty": "MEDIUM",
                "answer": "B",
                "explanation": "新解析",
                "tag_ids": [],
                "programming": None,
                "content_hash": digest,
                "is_duplicate": True,
                "duplicate_of_id": question_id,
                "on_duplicate": "update",
            }
        ],
    }
    response = client.post("/questions/import/docx/commit", json=payload)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["created"] == 0
    assert body["updated"] == 1
    assert body["queued_for_review"] == 0

    with TestingSession() as db:
        row = db.get(Question, question_id)
        assert row is not None
        assert row.question_code == "UPD-1"
        assert row.title == "新标题"
        assert row.answer == "B"
        assert row.difficulty == "MEDIUM"
        assert row.explanation == "新解析"
        assert db.scalar(select(func.count()).select_from(Question)) == 1

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_annotate_duplicates_marks_existing_hash():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        db.add(Organization(id=1, name="默认组织"))
        db.flush()
        admin = User(username="admin3", email="admin3@example.com", password_hash="test", role="admin", org_id=1)
        db.add(admin)
        db.flush()
        parsed = parse_plain_lines([
            "1. 重复检测题",
            "A. 1",
            "B. 2",
            "答案：A",
        ])
        persist_question(db, {**parsed["questions"][0], "question_code": "BANK-1"}, admin)
        db.commit()
        annotated = annotate_duplicates(db, parsed["questions"])
        assert annotated["duplicate_count"] == 1
        assert annotated["questions"][0]["is_duplicate"] is True
        assert annotated["questions"][0]["duplicate_of_code"] == "BANK-1"

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_excel_preview_returns_valid_rows_skips_bad_and_marks_duplicates():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        db.add(Organization(id=1, name="默认组织"))
        db.flush()
        admin = User(username="admin-xlsx", email="admin-xlsx@example.com", password_hash="test", role="admin", org_id=1)
        tag = Tag(name="Python", category="language", full_path="Python", depth=0)
        db.add_all([admin, tag])
        db.commit()
        db.refresh(admin)
        admin_id = admin.id
        existing = {
            "question_code": "XLSX-DUP",
            "type": "SINGLE_CHOICE",
            "title": "Existing",
            "content": "Stem for duplicate",
            "difficulty": "EASY",
            "answer": "A",
            "explanation": None,
            "tag_ids": [],
            "programming": None,
        }
        persist_question(db, existing, admin)
        db.commit()

    app = FastAPI()
    app.include_router(router)

    def override_db():
        with TestingSession() as db:
            yield db

    def override_admin():
        with TestingSession() as db:
            return db.get(User, admin_id)

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[current_user] = override_admin
    app.dependency_overrides[require_admin] = override_admin
    client = TestClient(app)

    good = ["XLSX-OK", "SINGLE_CHOICE", "New Q", "Brand new stem", "EASY", "A", None, "Python", None]
    dup = ["XLSX-NEW", "SINGLE_CHOICE", "Existing", "Stem for duplicate", "EASY", "A", None, "Python", None]
    bad = ["XLSX-BAD", "SINGLE_CHOICE", "Broken", "Missing answer", "EASY", None, None, "Python", None]
    response = client.post(
        "/questions/import/excel/preview",
        files={
            "file": (
                "questions.xlsx",
                make_xlsx([good, dup, bad]),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["count"] == 2
    assert body["error_count"] >= 1
    assert body["duplicate_count"] == 1
    assert body.get("batch_id")
    assert any(item["question_code"] == "XLSX-OK" and not item["is_duplicate"] for item in body["questions"])
    assert any(item["question_code"] == "XLSX-NEW" and item["is_duplicate"] for item in body["questions"])
    with TestingSession() as db:
        assert db.scalar(select(func.count()).select_from(Question)) == 1
        batch = db.get(QuestionImportBatch, body["batch_id"])
        assert batch is not None
        assert batch.status == "PENDING_CONFIRM"
        assert batch.error_count >= 1

    # Confirm path reuses docx/commit: importable + queue duplicate.
    ok_item = next(item for item in body["questions"] if item["question_code"] == "XLSX-OK")
    dup_item = next(item for item in body["questions"] if item["question_code"] == "XLSX-NEW")
    commit = client.post(
        "/questions/import/docx/commit",
        json={
            "source_name": "questions.xlsx",
            "batch_id": body["batch_id"],
            "questions": [ok_item, dup_item],
        },
    )
    assert commit.status_code == 200, commit.text
    assert commit.json()["created"] == 1
    assert commit.json()["queued_for_review"] == 1
    with TestingSession() as db:
        assert db.scalar(select(func.count()).select_from(Question)) == 2
        assert db.scalar(select(func.count()).select_from(QuestionImportReview)) == 1
        batch = db.get(QuestionImportBatch, body["batch_id"])
        assert batch.status == "COMPLETED"
        assert batch.created_count == 1
        assert batch.queued_count == 1

    listed = client.get("/questions/import/batches")
    assert listed.status_code == 200
    assert any(item["id"] == body["batch_id"] for item in listed.json()["items"])
    errors_file = client.get(f"/questions/import/batches/{body['batch_id']}/errors")
    assert errors_file.status_code == 200
    assert errors_file.headers["content-type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    )

    Base.metadata.drop_all(engine)
    engine.dispose()


def _tiny_png() -> bytes:
    return (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\x0f\x00"
        b"\x00\x01\x01\x00\x05\x18\xd8N\x00\x00\x00\x00IEND\xaeB`\x82"
    )


def test_excel_zip_preview_rewrites_assets():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        db.add(Organization(id=1, name="默认组织"))
        db.flush()
        admin = User(
            username="admin-zip",
            email="admin-zip@example.com",
            password_hash="test",
            role="admin",
            org_id=1,
        )
        tag = Tag(name="Python", category="language", full_path="Python", depth=0)
        db.add_all([admin, tag])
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
    app.dependency_overrides[current_user] = override_admin
    app.dependency_overrides[require_admin] = override_admin
    client = TestClient(app)

    row = [
        "ZIP-1",
        "SINGLE_CHOICE",
        "With image",
        "请观察：\n![示意图](assets/q001.png)\nA or B",
        "EASY",
        "A",
        None,
        "Python",
        None,
    ]
    xlsx = make_xlsx([row])
    zip_buf = BytesIO()
    with ZipFile(zip_buf, "w") as archive:
        archive.writestr("questions.xlsx", xlsx.getvalue())
        archive.writestr("assets/q001.png", _tiny_png())
    zip_buf.seek(0)

    response = client.post(
        "/questions/import/excel/preview",
        files={"file": ("pack.zip", zip_buf, "application/zip")},
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["count"] == 1
    assert body["assets_rewritten"] == 1
    content = body["questions"][0]["content"]
    assert "asset://" in content
    assert "assets/q001.png" not in content
    with TestingSession() as db:
        assert db.scalar(select(func.count()).select_from(QuestionAsset)) == 1
        assert db.scalar(select(func.count()).select_from(Question)) == 0

    Base.metadata.drop_all(engine)
    engine.dispose()


def make_multisheet_xlsx() -> BytesIO:
    """Main sheet without embedded options/answer; detail sheets supply them."""
    from app.question_import import (
        CASE_HEADERS_ZH,
        CHINESE_HEADERS,
        FILL_HEADERS_ZH,
        OPTIONS_HEADERS_ZH,
        RUBRIC_HEADERS_ZH,
    )

    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "题目"
    sheet.append(CHINESE_HEADERS)
    sheet.append([
        "MS-CHOICE",
        "单选题",
        "多表单选",
        "下列正确的是",
        "简单",
        "",
        None,
        "Python",
        "",
        "",
        "",
        "",
        "",
        "",
    ])
    sheet.append([
        "MS-FILL",
        "填空题",
        "多表填空",
        "C 语言整型关键字是 ____",
        "简单",
        "",
        None,
        "Python",
        "",
        "",
        "",
        "",
        "",
        "",
    ])
    sheet.append([
        "MS-PROG",
        "编程题",
        "多表编程",
        "实现两数之和",
        "中等",
        "",
        None,
        "Python",
        "",
        "Python 3",
        "2000",
        "131072",
        "",
        "",
    ])
    sheet.append([
        "MS-QA",
        "问答题",
        "多表问答",
        "简述栈与队列区别",
        "中等",
        "参考：栈后进先出，队列先进先出",
        None,
        "Python",
        "",
        "",
        "",
        "",
        "",
        "",
    ])

    options = workbook.create_sheet("选项")
    options.append(OPTIONS_HEADERS_ZH)
    options.append(["MS-CHOICE", "A", "int", "是", 1])
    options.append(["MS-CHOICE", "B", "integer", "否", 2])

    fills = workbook.create_sheet("填空答案")
    fills.append(FILL_HEADERS_ZH)
    fills.append(["MS-FILL", 1, "int;INT", "exact", "否"])

    cases = workbook.create_sheet("编程用例")
    cases.append(CASE_HEADERS_ZH)
    cases.append(["MS-PROG", "1 2", "3", 5, "否"])
    cases.append(["MS-PROG", "9 9", "18", 5, "是"])

    rubrics = workbook.create_sheet("问答评分")
    rubrics.append(RUBRIC_HEADERS_ZH)
    rubrics.append(["MS-QA", "正确对比结构", 5, "提到 LIFO/FIFO"])
    rubrics.append(["MS-QA", "举例", 5, None])

    stream = BytesIO()
    workbook.save(stream)
    stream.seek(0)
    return stream


def test_excel_multisheet_preview_merges_detail_sheets():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        db.add(Organization(id=1, name="默认组织"))
        db.flush()
        admin = User(
            username="admin-ms",
            email="admin-ms@example.com",
            password_hash="test",
            role="admin",
            org_id=1,
        )
        tag = Tag(name="Python", category="language", full_path="Python", depth=0)
        db.add_all([admin, tag])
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
    app.dependency_overrides[current_user] = override_admin
    app.dependency_overrides[require_admin] = override_admin
    client = TestClient(app)

    response = client.post(
        "/questions/import/excel/preview",
        files={
            "file": (
                "multi.xlsx",
                make_multisheet_xlsx(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["has_detail_sheets"] is True
    assert body["count"] == 4
    by_code = {item["question_code"]: item for item in body["questions"]}

    choice = by_code["MS-CHOICE"]
    assert choice["answer"] == "A"
    assert "A. int" in choice["content"]
    assert "B. integer" in choice["content"]

    fill = by_code["MS-FILL"]
    assert fill["answer"] == "int"

    prog = by_code["MS-PROG"]
    assert prog["programming"] is not None
    assert len(prog["programming"]["test_cases"]) == 2
    assert prog["programming"]["test_cases"][1]["is_public"] is False

    qa = by_code["MS-QA"]
    assert qa["qa_rubrics"] and len(qa["qa_rubrics"]) == 2
    assert qa["qa_rubrics"][0]["title"] == "正确对比结构"

    Base.metadata.drop_all(engine)
    engine.dispose()


def make_typed_sheets_xlsx() -> BytesIO:
    """Official-style per-type sheets with horizontal options / blanks."""
    from app.question_import import (
        CASE_HEADERS_ZH,
        CHOICE_SHEET_HEADERS_ZH,
        FILL_SHEET_HEADERS_ZH,
        PROGRAMMING_SHEET_HEADERS_ZH,
        RUBRIC_HEADERS_ZH,
        SHORT_ANSWER_SHEET_HEADERS_ZH,
        TRUE_FALSE_SHEET_HEADERS_ZH,
    )

    workbook = Workbook()
    guide = workbook.active
    guide.title = "填写说明"
    guide.append(["typed sheets fixture"])

    single = workbook.create_sheet("单选题")
    single.append(CHOICE_SHEET_HEADERS_ZH)
    single.append([
        "TS-SC",
        "分表单选",
        "下列正确的是",
        "assets/ts-sc.png",
        "简单",
        "int",
        "integer",
        "",
        "",
        "",
        "",
        "A",
        None,
        "Python",
        "",
    ])

    multi = workbook.create_sheet("多选题")
    multi.append(CHOICE_SHEET_HEADERS_ZH)
    multi.append([
        "TS-MC",
        "分表多选",
        "下列正确的有",
        "",
        "中等",
        "甲",
        "乙",
        "丙",
        "丁",
        "",
        "",
        "A,C",
        None,
        "Python",
        "",
    ])

    judge = workbook.create_sheet("判断题")
    judge.append(TRUE_FALSE_SHEET_HEADERS_ZH)
    judge.append(["TS-TF", "分表判断", "1+1=2", "", "简单", "正确", None, "Python", ""])

    fill = workbook.create_sheet("填空题")
    fill.append(FILL_SHEET_HEADERS_ZH)
    fill.append([
        "TS-FB",
        "分表填空",
        "关键字是 ____ 和 ____",
        "",
        "简单",
        "int",
        "float",
        "",
        "",
        None,
        "Python",
        "",
    ])

    prog = workbook.create_sheet("编程题")
    prog.append(PROGRAMMING_SHEET_HEADERS_ZH)
    prog.append([
        "TS-PG",
        "分表编程",
        "两数之和",
        "",
        "中等",
        "Python 3",
        "2000",
        "131072",
        "1 2",
        "3",
        None,
        "Python",
        "",
    ])

    short = workbook.create_sheet("问答题")
    short.append(SHORT_ANSWER_SHEET_HEADERS_ZH)
    short.append([
        "TS-SA",
        "分表问答",
        "简述栈",
        "sa.png;assets/sa-2.webp",
        "中等",
        "后进先出",
        None,
        "Python",
        "",
    ])

    cases = workbook.create_sheet("编程用例")
    cases.append(CASE_HEADERS_ZH)
    cases.append(["TS-PG", "2 3", "5", 5, "否"])
    cases.append(["TS-PG", "0 0", "0", 5, "是"])

    rubrics = workbook.create_sheet("问答评分")
    rubrics.append(RUBRIC_HEADERS_ZH)
    rubrics.append(["TS-SA", "定义准确", 5, "提到 LIFO"])

    stream = BytesIO()
    workbook.save(stream)
    stream.seek(0)
    return stream


def test_excel_typed_sheets_preview_all_six_types():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        db.add(Organization(id=1, name="默认组织"))
        db.flush()
        admin = User(
            username="admin-ts",
            email="admin-ts@example.com",
            password_hash="test",
            role="admin",
            org_id=1,
        )
        tag = Tag(name="Python", category="language", full_path="Python", depth=0)
        db.add_all([admin, tag])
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
    app.dependency_overrides[current_user] = override_admin
    app.dependency_overrides[require_admin] = override_admin
    client = TestClient(app)

    response = client.post(
        "/questions/import/excel/preview",
        files={
            "file": (
                "typed.xlsx",
                make_typed_sheets_xlsx(),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["count"] == 6
    by_code = {item["question_code"]: item for item in body["questions"]}

    sc = by_code["TS-SC"]
    assert sc["type"] == "SINGLE_CHOICE"
    assert sc["answer"] == "A"
    assert "A. int" in sc["content"]
    assert "B. integer" in sc["content"]
    assert "![题目图片](assets/ts-sc.png)" in sc["content"]

    mc = by_code["TS-MC"]
    assert mc["type"] == "MULTIPLE_CHOICE"
    assert mc["answer"] == ["A", "C"]

    tf = by_code["TS-TF"]
    assert tf["type"] == "TRUE_FALSE"
    assert tf["answer"] is True

    fb = by_code["TS-FB"]
    assert fb["type"] == "FILL_BLANK"
    assert fb["answer"] == ["int", "float"]

    pg = by_code["TS-PG"]
    assert pg["type"] == "PROGRAMMING"
    assert pg["programming"] is not None
    assert len(pg["programming"]["test_cases"]) == 2
    assert pg["programming"]["test_cases"][1]["is_public"] is False

    sa = by_code["TS-SA"]
    assert sa["type"] == "SHORT_ANSWER"
    assert sa["answer"] == "后进先出"
    assert sa["qa_rubrics"] and sa["qa_rubrics"][0]["title"] == "定义准确"
    assert "![题目图片](assets/sa.png)" in sa["content"]
    assert "![题目图片](assets/sa-2.webp)" in sa["content"]

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_excel_embedded_floating_image_is_extracted():
    """Pictures inserted into the workbook (Insert → Picture) are stored as assets."""
    from openpyxl.drawing.image import Image as XLImage

    from app.question_import import CHOICE_SHEET_HEADERS_ZH, extract_xlsx_embedded_images

    png_path = BytesIO(_tiny_png())
    workbook = Workbook()
    guide = workbook.active
    guide.title = "填写说明"
    guide.append(["embedded image fixture"])
    single = workbook.create_sheet("单选题")
    single.append(CHOICE_SHEET_HEADERS_ZH)
    single.append([
        "EM-SC",
        "内嵌图单选",
        "见图回答",
        "",
        "简单",
        "对",
        "错",
        "",
        "",
        "",
        "",
        "A",
        None,
        "Python",
        "",
    ])
    image = XLImage(png_path)
    image.anchor = "D2"
    single.add_image(image)
    stream = BytesIO()
    workbook.save(stream)
    xlsx_bytes = stream.getvalue()

    mapped = extract_xlsx_embedded_images(xlsx_bytes)
    assert "单选题" in mapped
    assert 2 in mapped["单选题"]
    assert mapped["单选题"][2][0][0][:8] == b"\x89PNG\r\n\x1a\n"

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        db.add(Organization(id=1, name="默认组织"))
        db.flush()
        admin = User(
            username="admin-emb",
            email="admin-emb@example.com",
            password_hash="test",
            role="admin",
            org_id=1,
        )
        tag = Tag(name="Python", category="language", full_path="Python", depth=0)
        db.add_all([admin, tag])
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
    app.dependency_overrides[current_user] = override_admin
    app.dependency_overrides[require_admin] = override_admin
    client = TestClient(app)

    response = client.post(
        "/questions/import/excel/preview",
        files={
            "file": (
                "embedded.xlsx",
                BytesIO(xlsx_bytes),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["count"] == 1
    assert body["assets_rewritten"] >= 1
    content = body["questions"][0]["content"]
    assert "asset://" in content
    assert "见图回答" in content
    with TestingSession() as db:
        assert db.scalar(select(func.count()).select_from(QuestionAsset)) == 1

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_parse_stem_image_refs_ignores_dispimg_and_bare_numbers():
    from app.question_import import parse_stem_image_refs

    assert parse_stem_image_refs('=DISPIMG("ID_A6FF8A86",1)') == []
    assert parse_stem_image_refs('_xlfn.DISPIMG("ID_ABC",1)') == []
    assert parse_stem_image_refs("1") == []
    assert parse_stem_image_refs("assets/sc-001.png") == ["![题目图片](assets/sc-001.png)"]
    assert parse_stem_image_refs("sc-001.png") == ["![题目图片](assets/sc-001.png)"]


def _build_dispimg_xlsx() -> bytes:
    """Minimal workbook with WPS-style cellimages.xml + DISPIMG formula in 题干图片."""
    from app.question_import import CHOICE_SHEET_HEADERS_ZH

    png = _tiny_png()
    workbook = Workbook()
    guide = workbook.active
    guide.title = "填写说明"
    guide.append(["dispimg fixture"])
    single = workbook.create_sheet("单选题")
    single.append(CHOICE_SHEET_HEADERS_ZH)
    single.append([
        "DI-SC",
        "单元格内图片",
        "见图回答",
        '=DISPIMG("ID_A6FF8A86",1)',
        "简单",
        "对",
        "错",
        "",
        "",
        "",
        "",
        "A",
        None,
        "Python",
        "",
    ])
    stream = BytesIO()
    workbook.save(stream)
    raw = stream.getvalue()

    cellimages_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<etc:cellImages xmlns:etc="http://www.wps.cn/officeDocument/2017/etCustomData"
 xmlns:xdr="http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing"
 xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
 xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <etc:cellImage>
    <xdr:pic>
      <xdr:nvPicPr>
        <xdr:cNvPr id="1" name="ID_A6FF8A86"/>
        <xdr:cNvPicPr/>
      </xdr:nvPicPr>
      <xdr:blipFill>
        <a:blip r:embed="rId1"/>
        <a:stretch><a:fillRect/></a:stretch>
      </xdr:blipFill>
      <xdr:spPr>
        <a:xfrm><a:off x="0" y="0"/><a:ext cx="1" cy="1"/></a:xfrm>
        <a:prstGeom prst="rect"><a:avLst/></a:prstGeom>
      </xdr:spPr>
    </xdr:pic>
  </etc:cellImage>
</etc:cellImages>
"""
    cellimages_rels = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1"
    Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"
    Target="media/image_cell.png"/>
</Relationships>
"""
    out = BytesIO()
    with ZipFile(BytesIO(raw), "r") as zin, ZipFile(out, "w") as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            if info.filename == "[Content_Types].xml" and b"cellimages.xml" not in data:
                data = data.replace(
                    b"</Types>",
                    b'<Override PartName="/xl/cellimages.xml" '
                    b'ContentType="application/vnd.wps-officedocument.cellimage+xml"/>'
                    b"</Types>",
                )
            zout.writestr(info, data)
        zout.writestr("xl/media/image_cell.png", png)
        zout.writestr("xl/cellimages.xml", cellimages_xml.encode("utf-8"))
        zout.writestr("xl/_rels/cellimages.xml.rels", cellimages_rels.encode("utf-8"))
    return out.getvalue()


def test_excel_dispimg_cell_image_is_extracted():
    """WPS/Excel in-cell DISPIMG pictures are stored as assets (no missing assets/ warning)."""
    from app.question_import import extract_xlsx_embedded_images

    xlsx_bytes = _build_dispimg_xlsx()
    mapped = extract_xlsx_embedded_images(xlsx_bytes)
    assert "单选题" in mapped
    assert 2 in mapped["单选题"]
    assert mapped["单选题"][2][0][0][:8] == b"\x89PNG\r\n\x1a\n"

    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        db.add(Organization(id=1, name="默认组织"))
        db.flush()
        admin = User(
            username="admin-disp",
            email="admin-disp@example.com",
            password_hash="test",
            role="admin",
            org_id=1,
        )
        tag = Tag(name="Python", category="language", full_path="Python", depth=0)
        db.add_all([admin, tag])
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
    app.dependency_overrides[current_user] = override_admin
    app.dependency_overrides[require_admin] = override_admin
    client = TestClient(app)

    response = client.post(
        "/questions/import/excel/preview",
        files={
            "file": (
                "dispimg.xlsx",
                BytesIO(xlsx_bytes),
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["count"] == 1
    assert body["assets_rewritten"] >= 1
    warnings = " ".join(str(item) for item in (body.get("warnings") or []))
    assert "assets/=DISPIMG" not in warnings
    assert "assets/" not in warnings or "已从 Excel 内嵌图片提取" in warnings
    content = body["questions"][0]["content"]
    assert "asset://" in content
    assert "见图回答" in content
    assert "DISPIMG" not in content
    with TestingSession() as db:
        assert db.scalar(select(func.count()).select_from(QuestionAsset)) == 1

    Base.metadata.drop_all(engine)
    engine.dispose()


def test_official_template_samples_preview():
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as db:
        db.add(Organization(id=1, name="默认组织"))
        db.flush()
        admin = User(
            username="admin-ot",
            email="admin-ot@example.com",
            password_hash="test",
            role="admin",
            org_id=1,
        )
        root = Tag(name="C语言", category="knowledge")
        set_tag_path(root, None)
        db.add(root)
        db.flush()
        child = Tag(name="基础", category="knowledge")
        set_tag_path(child, root)
        db.add_all([admin, child])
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
    app.dependency_overrides[current_user] = override_admin
    app.dependency_overrides[require_admin] = override_admin
    client = TestClient(app)

    stream = template_file(tag_tree=[("C语言", ["基础"])])
    response = client.post(
        "/questions/import/excel/preview",
        files={
            "file": (
                "template.xlsx",
                stream,
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            )
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["count"] == 6
    types = {item["type"] for item in body["questions"]}
    assert types == {
        "SINGLE_CHOICE",
        "MULTIPLE_CHOICE",
        "TRUE_FALSE",
        "FILL_BLANK",
        "PROGRAMMING",
        "SHORT_ANSWER",
    }

    Base.metadata.drop_all(engine)
    engine.dispose()

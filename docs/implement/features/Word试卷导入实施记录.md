# Word 试卷导入实施记录

依据用户《Word 试卷导入功能开发方案》第一阶段交付；第二阶段 Excel 通过统一 DTO 预留。

## 架构结论（现有系统）

| 能力 | 现状 |
|---|---|
| 栈 | Vue3 + FastAPI + PostgreSQL / Alembic |
| 题库 | `questions` + `question_tags` + 编程子表 |
| 试卷 | `exams`（草稿/发布）+ `exam_questions(question_id, position, score)` |
| 约束 | **试卷题目必须引用题库 `questions.id`**，不能只建试卷不建题 |

因此「导入试卷」会：**写入/复用题库题目 → 创建 DRAFT 考试 → 挂接 `exam_questions`**。界面中「同步题库」开关说明该约束，保持开启。

## 统一数据结构

`backend/app/paper_import_dto.py`

- `ParsedDocument` / `ParsedPaperMeta` / `ParsedQuestion`
- Word 解析输出此结构；后续 Excel/JSON 解析器应对齐同一 DTO，再经校验 → 确认 → 入库

## 后端

| 路径 | 说明 |
|---|---|
| `GET /api/import/word/limits` | 上传大小等配置（来自 `settings.max_upload_bytes`） |
| `POST /api/import/word/preview` | 上传解析，**不入库** |
| `POST /api/import/word/commit-bank` | 确认写入题库（重复策略：全部/跳过/人工审核） |
| `POST /api/import/word/commit-exam` | 确认创建草稿考试并挂题 |

解析增强（`paper_import_parse.py` + 既有 `question_import*`）：

- 试卷名 / 总分 / 时长 / 课程
- 章节分组（选择题/简答题/程序题等）
- 题号与选项多种写法、同行选项拆分、Word 自动编号
- 题内分值、`（5分）`
- 文末「参考答案」区回填
- 解析状态：`recognized` / `needs_review` / `failed`
- DOCX 内嵌图 → `asset://`；`.doc` 需 LibreOffice

文件大小：与 `Settings.max_upload_bytes` 统一（默认 5MB，可用环境变量调整）。

## 前端

- 题库管理 → **导入题目** → `/admin/import/word?mode=bank`
- 考试管理 → **导入试卷** → `/admin/import/word?mode=exam`
- 四步向导：上传 → 解析 → 预览校对（改题型/答案/分值/标签/删增/排序选中）→ 确认导入与结果

保留原有 Excel 导入与旧版 docx 确认页，避免打断现网流程。

## 测试

```bash
cd backend && PYTHONPATH=. .venv/bin/pytest tests/test_paper_import.py tests/test_docx_import.py -q
```

## 已知限制

- 扫描版 PDF / 复杂公式 / 无文本图片题：需人工校对或后续 OCR
- 「仅创建试卷、不入库」与现模型冲突，本阶段按兼容方案始终入库并挂接
- 方案级多工作表 Excel / ZIP 图片包仍属第二阶段

## 数据库

本阶段**无新迁移**（复用 `questions` / `exams` / `exam_questions` / `question_import_reviews` / `content_hash`）。

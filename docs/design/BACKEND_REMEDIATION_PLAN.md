# Test WebSite — 后端功能修复设计方案

> 日期：2026-11-09
> 基线：Phase 2 Step 3.2+（工作区未提交）
> 配套文档：`FRONTEND_ARCH_PROPOSAL_v2.md`
> 原则：**后端是契约的权威来源**。前端校验只能"提前拦截"，不能替代后端校验。

---

## 0. 修复总览

本次修复分为三类：

| 类别 | 目标 | 涉及 |
|---|---|---|
| **A. 正确性修复** | 消除会导致数据错误、语义错误、安全越权的缺陷 | B4、B6、B9、B10 |
| **B. 契约补全** | 补齐前端必需的接口/字段，让前端不必依赖逆向解析 | B1、B2、B3、B5、B8 |
| **C. 工程增强** | 认证体系、限流、可观测性 | B7、B11、B12 |

**优先级**：P0 = 阻塞前端开发或存在安全风险；P1 = 阻塞 F4/F5；P2 = 体验与生产就绪。

| 编号 | 标题 | 类别 | 优先级 | 影响前端阶段 |
|---|---|---|---|---|
| B1 | 题目响应增加结构化 `options` | 契约 | **P0** | F2 |
| B2 | 成绩单增加 `correct_answer` / `explanation` | 契约 | **P0** | F4 |
| B3 | 我的作答记录 / 管理员查看作答 | 契约 | P1 | F8+ |
| B4 | 分页 `total` 改用 `count()` | 正确性 | P1 | F3 |
| B5 | 考试题目接口补 `programming` 配置 | 契约 | P1 | F4 |
| B6 | 禁止 PUT 覆盖已被引用题目 | 正确性 | **P0** | F5 |
| B7 | 刷新令牌 / HttpOnly Cookie | 工程 | P2 | — |
| B8 | 考试列表附带我的历史成绩 | 契约 | P2 | F8+ |
| B9 | `question_code` / `position` 一致性收紧 | 正确性 | P1 | F5/F6 |
| B10 | 作答并发保存的幂等与冲突处理 | 正确性 | P1 | F4 |
| B11 | 统一错误响应结构 | 工程 | P1 | 全局 |
| B12 | 请求限流与审计日志 | 工程 | P2 | — |

---

## 1. B1 — 题目响应增加结构化 `options`【P0】

### 1.1 问题

题目选项内嵌在 `content` 文本（`"题干\nA. x\nB. y"`）。前端必须写正则解析器还原选项，这是**对后端隐式协议的逆向依赖**：后端任何一次格式调整都会静默破坏前端渲染，且无法被类型系统或测试发现。

### 1.2 方案

**不改数据库**，在响应序列化阶段派生 `options`。

`backend/app/question_schemas.py`：

```python
class QuestionOption(BaseModel):
    key: str
    text: str

class QuestionPublic(BaseModel):
    id: int
    question_code: str
    type: QuestionType
    title: str
    content: str
    options: list[QuestionOption] = []   # 选择题非空，其他题型为空
    difficulty: Difficulty
    created_at: datetime
    tags: list[TagOut]
    programming: dict[str, Any] | None = None
```

新增解析工具 `backend/app/question_content.py`：

```python
import re

OPTION_LINE = re.compile(r"^\s*([A-Z])\s*[.．、)）]\s*(.*)$")


def parse_options(content: str, question_type: str) -> list[dict[str, str]]:
    """Derive structured options from the embedded content text.

    Returns [] for non-choice types. Mirrors the frontend fallback parser so
    that both sides agree on the legacy format.
    """
    if question_type not in ("SINGLE_CHOICE", "MULTIPLE_CHOICE", "TRUE_FALSE"):
        return []

    lines = content.splitlines()
    options: list[dict[str, str]] = []
    for line in lines:
        m = OPTION_LINE.match(line)
        if m:
            options.append({"key": m.group(1), "text": m.group(2).strip()})

    # A single stray line matching the pattern is far more likely to be prose
    # than a real option list.
    if len(options) < 2:
        return []
    return options
```

`backend/app/question_routes.py` → `serialize_question()`：

```python
data = {
    'id': q.id, 'question_code': q.question_code, 'type': q.type,
    'title': q.title, 'content': q.content,
    'options': parse_options(q.content, q.type),
    'difficulty': q.difficulty, 'created_at': q.created_at,
    'tags': tags, 'programming': None,
}
```

### 1.3 前端适配

`api/types.ts` 增加：

```ts
export interface QuestionOption {
  key: string
  text: string
}
```

`QuestionBase` 增加 `options: QuestionOption[]`。

`utils/content.ts` 降级为**兼容回退**：

```ts
export function resolveQuestionOptions(q: Question): ParsedContent {
  if (q.options?.length) {
    return { stem: stripOptionLines(q.content), options: q.options }
  }
  return parseQuestionContent(q.content)   // 回退
}
```

### 1.4 验收

- `GET /api/questions` 与 `GET /api/questions/{id}` 的每项含 `options`
- 选择题 `options.length >= 2`，非选择题 `options == []`
- `options` 的 key 集合与 `answer`（单选/多选）的 key 集合一致（不一致时后端应记 warning 日志）
- 解析器单测 ≥ 10 用例，后端与前端各一份，**同一组 fixture**

---

## 2. B2 — 成绩单增加 `correct_answer` / `explanation`【P0】

### 2.1 问题

`ResultAnswer` 只有 `answer`（学生答案）、`earned_score`、`is_correct`，**没有标准答案和解析**。交卷后学生看到"对/错"，却不知道正确答案是什么、为什么错。这是考试系统的核心缺失。

### 2.2 方案

`backend/app/attempt_schemas.py`：

```python
class ResultAnswer(BaseModel):
    exam_question_id: int
    position: int
    title: str
    type: str
    answer: Any                      # 学生作答
    correct_answer: Any = None       # 标准答案
    explanation: str | None = None   # 解析
    earned_score: int | None
    is_correct: bool | None
```

`backend/app/attempt_routes.py` → `result_payload()`：

```python
answers.append({
    "exam_question_id": link.id,
    "position": link.position,
    "title": question.title,
    "type": question.type,
    "answer": item.answer if item else None,
    "correct_answer": question.answer,     # ← 新增
    "explanation": question.explanation,   # ← 新增
    "earned_score": item.earned_score if item else None,
    "is_correct": item.is_correct if item else None,
})
```

### 2.3 权限校验（关键）

**必须**确保学生只在**自己已提交的**作答上看到标准答案。

现有 `get_owned_attempt()` 已保证只有 owner 或 admin 能访问，`result_payload()` 只在 `status != IN_PROGRESS` 时可达（`get_attempt_result` 的 409 检查 + `submit` 返回）。因此**不会**泄露未提交的答案。

> ⚠️ **必须补测试**：构造 `IN_PROGRESS` 状态，断言 `GET /attempts/{id}/result` 返回 409，且响应体中不含 `correct_answer`。

### 2.4 前端适配

```ts
export interface ResultAnswer {
  exam_question_id: number
  position: number
  title: string
  type: QuestionType
  answer: AnswerValue
  correct_answer: AnswerValue
  explanation: string | null
  earned_score: number | null
  is_correct: boolean | null
}
```

成绩单页增加「展开解析」行。

### 2.5 验收

- 交卷后成绩单可展示每题的标准答案与解析
- `IN_PROGRESS` 状态访问结果接口 → 409，不泄露答案
- 编程题 `correct_answer` 为 `null`（Judge0 未接入），前端标注「待评测」

---

## 3. B5 — 考试题目接口补 `programming` 配置【P1】

### 3.1 问题

`GET /api/exams/{exam_id}/questions` 返回的 `ExamQuestionItem` **不含 `programming`**。学生端在考试中遇到编程题时，渲染不出允许语言、时限、内存限制。

### 3.2 方案

`backend/app/exam_question_schemas.py`：

```python
class ExamQuestionItem(BaseModel):
    question_id: int
    question_code: str
    type: str
    title: str
    content: str
    options: list[dict[str, str]] = []     # ← 同步 B1
    difficulty: str
    position: int
    score: int
    programming: dict[str, Any] | None = None   # ← 新增：仅公开用例
```

`backend/app/exam_question_routes.py` → `build_item()`：

```python
def build_item(link: ExamQuestion, question: Question) -> dict:
    programming = None
    if question.type == "PROGRAMMING":
        p = db.scalar(...)  # 需要传入 db
        ...
```

> `build_item()` 当前签名没有 `db`，需改为 `build_item(db, link, question)`。

**安全要求**：`test_cases` **只返回 `is_public=true`** 的（与 `serialize_question` 对学生的处理一致）。

### 3.3 验收

- 考试题目列表中编程题含 `programming.allowed_languages` / `time_limit_ms` / `memory_limit_kb`
- 学生可见的 `test_cases` 不含私有用例

---

## 4. B4 — 分页 `total` 改用 `count()`【P1】

### 4.1 问题

`backend/app/exam_routes.py`：

```python
total = len(db.scalars(stmt).all())   # ← 全量取行，只为了数个数
```

考试数量大时会造成内存与延迟问题。同样的模式需要检查题库接口。

### 4.2 方案

```python
from sqlalchemy import func

total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
```

`question_routes.py` 的 `list_questions` 已经用了正确写法（`func.count()`），仅 `exam_routes.py` 需要修正。

**同时修正 `total` 的一致性**：`stmt` 中包含 `order_by`，`select(func.count()).select_from(stmt.subquery())` 会把 ORDER BY 带进子查询，PostgreSQL 通常可接受，但更稳妥的写法是：

```python
count_stmt = select(func.count()).select_from(stmt.order_by(None).subquery())
total = db.scalar(count_stmt) or 0
```

### 4.3 验收

- `GET /api/exams?page=2` 的 `total` 与 `len(items)` 一致（不截断时）
- 大数据量下响应时间不随考试总数线性增长

---

## 5. B6 — 禁止 PUT 覆盖已被引用题目【P0】

### 5.1 问题（**数据正确性 + 安全**）

`PUT /api/questions/{id}` 是**全量替换**，会：

1. 删除并重建 `ProgrammingProblem` 与**全部** `TestCase`（ID 变化，私有用例数据有丢失风险）
2. 覆盖 `answer` / `explanation` / `content`

若该题目已被某个**已发布**的考试引用，则：

- 进行中的考试会看到**内容被改过**的题目
- 已提交的历史作答，其 `correct_answer` 与题目当前状态**不一致**（成绩单会显示错误的正确答案）
- 私有测试用例可能被管理员误删

### 5.2 方案

**分级策略**：

| 题目状态 | PUT | PATCH | DELETE |
|---|---|---|---|
| 无任何考试引用 | ✅ 允许 | ✅ 允许 | ✅ 允许 |
| 仅被 DRAFT 考试引用 | ✅ 允许 | ✅ 允许 | ❌ 409 |
| 被 PUBLISHED 考试引用 | ❌ 409 | ⚠️ 仅允许非内容字段 | ❌ 409 |

`backend/app/question_routes.py`：

```python
def question_reference_state(db: Session, question_id: int) -> str:
    """Return 'none' | 'draft' | 'published'."""
    published = db.scalar(
        select(func.count())
        .select_from(ExamQuestion.__table__)
        .join(Exam, Exam.id == ExamQuestion.exam_id)
        .where(
            ExamQuestion.question_id == question_id,
            Exam.status == "PUBLISHED",
        )
    ) or 0
    if published:
        return "published"

    draft = db.scalar(
        select(func.count())
        .select_from(ExamQuestion.__table__)
        .join(Exam, Exam.id == ExamQuestion.exam_id)
        .where(
            ExamQuestion.question_id == question_id,
            Exam.status == "DRAFT",
        )
    ) or 0
    return "draft" if draft else "none"
```

`update_question()`（PUT）开头：

```python
state = question_reference_state(db, question_id)
if state == "published":
    raise HTTPException(
        status_code=409,
        detail="Question is used by a published exam; use PATCH or unpublish the exam first",
    )
```

`delete_question()`：

```python
state = question_reference_state(db, question_id)
if state != "none":
    raise HTTPException(
        status_code=409,
        detail="Question is referenced by an exam and cannot be deleted",
    )
```

> 注：`delete_question` 当前**没有任何引用检查**，直接 `db.delete(q)`。数据库层 `exam_questions.question_id` 是 `ondelete="RESTRICT"`，所以会抛 `IntegrityError`（500）而不是友好的 409。**这是必须修的缺陷。**

### 5.3 PATCH 的额外限制

被 PUBLISHED 考试引用的题目，PATCH 应**仅允许非语义字段**，例如：

- 允许：`explanation`（不影响判分）、`tag_ids`、`difficulty`（仅展示用，需谨慎）
- 禁止：`content`、`answer`、`type`、`programming`

实现：

```python
PUBLISHED_LOCKED_FIELDS = {"content", "answer", "type", "programming"}

if state == "published" and (PUBLISHED_LOCKED_FIELDS & provided):
    raise HTTPException(
        status_code=409,
        detail=(
            f"Cannot modify {sorted(PUBLISHED_LOCKED_FIELDS & provided)} "
            "while the question is used by a published exam"
        ),
    )
```

### 5.4 前端适配

- 编辑页对被发布考试引用的题目：内容字段 **disabled**，只允许改解析/标签；保存时只提交允许字段
- 删除 409 → 提示「该题目已被考试引用，无法删除」
- PUT 409 → 提示「该题目已被已发布考试引用，请使用局部更新或先撤销发布」

### 5.5 验收

- 题目被 PUBLISHED 考试引用 → PUT 返回 409
- 题目被 PUBLISHED 考试引用 → PATCH `content` 返回 409，PATCH `explanation` 成功
- 题目被任何考试引用 → DELETE 返回 **409**（不是 500）
- 题目无引用 → DELETE 成功

---

## 6. B9 — `question_code` / `position` 一致性收紧【P1】

### 6.1 问题

- `question_code` 仅 `max_length=40`，**无格式约束**，允许空格、中文、重复语义
- `exam_questions.position` 与 `score` 无上限；`position` 可以是 999999
- 组卷时前端无法预判 position 冲突

### 6.2 方案

`question_code` 约束为可读、可排序的编码：

```python
QUESTION_CODE_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,39}$"
```

`position` / `score` 上限：

```python
class ExamQuestionAdd(BaseModel):
    question_id: int = Field(gt=0)
    position: int = Field(ge=1, le=999)
    score: int = Field(ge=1, le=1000)
```

### 6.3 前端适配

`utils/validation.ts` 镜像上述约束，编辑器内即时提示。

### 6.4 验收

- 非法 `question_code` → 422
- `position > 999` → 422

---

## 7. B10 — 作答并发保存的幂等与冲突处理【P1】

### 7.1 问题

`PUT /api/attempts/{id}/answers` 在 `attempt_answers` 上有唯一约束 `(attempt_id, exam_question_id)`。当前实现用「先查后插」：

```python
item = db.scalar(select(AttemptAnswer).where(...))
if item is None:
    item = AttemptAnswer(...)
    db.add(item)
else:
    item.answer = payload.answer
```

**并发下两个请求都查不到** → 都走 insert → 第二个触发 `IntegrityError` → **500**。前端在防抖 + 立即 flush 的策略下存在并发窗口。

### 7.2 方案

用 PostgreSQL 的 `ON CONFLICT DO UPDATE` 原子 upsert：

```python
from sqlalchemy.dialects.postgresql import insert

stmt = (
    insert(AttemptAnswer)
    .values(
        attempt_id=attempt.id,
        exam_question_id=link.id,
        answer=payload.answer,
    )
    .on_conflict_do_update(
        index_elements=["attempt_id", "exam_question_id"],
        set_={"answer": payload.answer, "earned_score": None, "is_correct": None},
    )
    .returning(AttemptAnswer)
)
item = db.execute(stmt).scalar_one()
db.commit()
db.refresh(item)
```

同时在 `save_answer` 中**包裹 IntegrityError → 409**（而非 500）。

### 7.3 前端适配

并发保存若返回 409「作答已结束」，按超时逻辑接管。

### 7.4 验收

- 同一 `exam_question_id` 并发 PUT 10 次 → 全部 200，DB 中仅 1 行
- 并发超时不产生 500

---

## 8. B11 — 统一错误响应结构【P1】

### 8.1 问题

FastAPI 的错误响应形态不统一：

| 场景 | `detail` 形态 |
|---|---|
| `HTTPException(detail="Exam not found")` | 字符串 |
| `HTTPException(detail=exc.errors(...))` | **数组**（422 校验错误） |
| FastAPI 内置请求校验失败 | 数组 |
| 未捕获异常 | 500，`Internal Server Error`（纯文本） |

前端因此需要针对 422 写两套解析逻辑。

### 8.2 方案

统一异常处理器：

```python
# backend/app/errors.py
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


def register_exception_handlers(app: FastAPI) -> None:
    @app.exception_handler(StarletteHTTPException)
    async def http_exc_handler(request: Request, exc: StarletteHTTPException):
        return JSONResponse(
            status_code=exc.status_code,
            content={
                "error": {
                    "code": _code_for(exc.status_code),
                    "message": exc.detail if isinstance(exc.detail, str) else "Request failed",
                    "details": None if isinstance(exc.detail, str) else exc.detail,
                }
            },
            headers=getattr(exc, "headers", None),
        )

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request: Request, exc: RequestValidationError):
        return JSONResponse(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Request validation failed",
                    "details": _jsonable_errors(exc.errors()),
                }
            },
        )
```

`_jsonable_errors()` 需剥离 `ctx` 中的 `ValueError` 实例（不可 JSON 序列化）：

```python
def _jsonable_errors(errors: list[dict]) -> list[dict]:
    out = []
    for err in errors:
        e = {k: v for k, v in err.items() if k != "ctx"}
        loc = e.get("loc")
        if isinstance(loc, tuple):
            e["loc"] = list(loc)
        out.append(e)
    return out
```

### 8.3 前端适配

`api/errors.ts` 解析新结构：

```ts
const payload = err.response?.data
if (payload?.error) {
  return new ApiError(status, payload.error.code, mapMessage(status, payload.error.message), payload.error.details)
}
```

**必须保留对旧格式的兼容**（灰度期两种都可能返回）。

### 8.4 验收

- 404 → `{"error":{"code":"NOT_FOUND","message":"Exam not found","details":null}}`
- 422 → `details` 为可 JSON 序列化的数组
- 500 → 同样结构，且**不泄漏堆栈**

---

## 9. B3 / B8 — 我的成绩与统计【P1 / P2】

### 9.1 B3：学生作答记录

```python
# backend/app/attempt_schemas.py
class MyAttemptOut(BaseModel):
    attempt_id: int
    exam_id: int
    exam_title: str
    status: str
    total_score: int | None
    max_score: int
    started_at: datetime
    submitted_at: datetime | None

class MyAttemptPage(BaseModel):
    items: list[MyAttemptOut]
    total: int
    page: int
    page_size: int
```

```python
# backend/app/attempt_routes.py
@router.get("/my/attempts", response_model=MyAttemptPage)
def list_my_attempts(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    exam_id: int | None = Query(None, ge=1),
    status: str | None = Query(None),
    db: Session = Depends(get_db),
    user: User = Depends(current_user),
):
    ...
```

> **路径选择**：用 `/api/my/attempts` 而非 `/api/attempts/mine`，避免与 `/api/attempts/{attempt_id}` 的路径参数冲突（`mine` 会被当作 `attempt_id` 解析导致 422）。

### 9.2 B3：管理员查看作答（班级统计）

```python
@router.get("/exams/{exam_id}/attempts", response_model=AttemptPage)
def list_exam_attempts(
    exam_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    admin: User = Depends(require_admin),
):
    ...
```

附加聚合：

```python
class ExamAttemptStats(BaseModel):
    attempt_count: int
    submitted_count: int
    avg_score: float | None
    max_score_observed: int
    pass_rate: float | None   # 需定义及格线
```

### 9.3 B8：考试列表附带我的最好成绩

```python
class ExamOut(BaseModel):
    ...
    my_best_score: int | None = None      # 仅学生有意义
    my_attempt_count: int = 0
```

实现用 `LEFT JOIN` + 子查询，避免 N+1。

### 9.4 前端适配

新增页面 `views/student/MyAttempts.vue`（成绩历史）与 `views/admin/ExamAttempts.vue`（班级视图）。

---

## 10. B7 — 刷新令牌 / HttpOnly Cookie【P2】

### 10.1 问题

- 访问令牌有效期 60 分钟（`ACCESS_TOKEN_EXPIRE_MINUTES=60`），过期后用户被硬性登出
- 令牌存在 `sessionStorage` → 关闭标签页即丢失
- 无撤销机制（`is_active=False` 立即生效，但令牌无法主动吊销）
- 生产环境 `sessionStorage` 存 JWT 有 XSS 泄露风险

### 10.2 方案（分两步，避免一次改动过大）

**Step 1（P2，后端先行）**：增加刷新令牌

```python
# backend/app/schemas.py
class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
```

新增 `refresh_tokens` 表：

```
refresh_tokens
  id / user_id / token_hash / expires_at / revoked_at / created_at
```

- 刷新令牌只存**哈希**（Argon2/SHA-256），明文仅在签发时返回一次
- 轮换（rotation）：每次刷新签发新令牌并吊销旧的
- 检测重放：若已吊销的刷新令牌被再次使用 → 吊销该用户全部刷新令牌

**Step 2（P2，前端 + 后端）**：切换到 HttpOnly Cookie

- `Set-Cookie: refresh_token=...; HttpOnly; Secure; SameSite=Lax; Path=/api/auth`
- 访问令牌改为短时效（15 分钟）+ 内存存储，前端遇 401 静默刷新重试一次
- **需要 CSRF 防护**：Cookie 的 `SameSite=Lax` + 自定义 `X-CSRF-Token` 头双提交

### 10.3 迁移兼容期

后端同时支持 `Authorization: Bearer` 与 Cookie，前端通过 `VITE_AUTH_MODE` 环境变量切换：

- `cookie`（生产推荐）
- `bearer`（本地开发，便于调试）

### 10.4 验收

- 访问令牌过期后，前端自动刷新并重放原请求，用户无感
- 刷新令牌重放被检测，用户被强制重新登录
- Cookie 模式下 JS 无法读取令牌

---

## 11. B12 — 限流与审计日志【P2】

### 11.1 限流

Redis 已由 `docker-compose.yml` 提供，但当前**未接入应用**。

```python
# backend/app/middleware.py
class RateLimitMiddleware(BaseIMiddleware):
    async def dispatch(self, request, call_next):
        ...
```

策略（按用户 + IP 组合）：

| 端点 | 限制 |
|---|---|
| `/api/auth/login` | 10 次 / 分钟 / IP（防爆破） |
| `/api/auth/register` | 5 次 / 小时 / IP |
| `/api/exams/{id}/attempts` | 20 次 / 小时 / 用户 |
| `/api/attempts/{id}/answers` | 120 次 / 分钟 / 用户（防刷） |
| 其他 | 300 次 / 分钟 / 用户 |

超限 → **429** + `Retry-After` 头。

### 11.2 审计日志

记录敏感操作：

| 操作 | 记录内容 |
|---|---|
| 登录成功/失败 | username, ip, user_agent, 结果 |
| 题库增删改 | 操作者, 题目 id, 变更字段 |
| 考试发布 | 操作者, exam_id |
| 组卷变更 | 操作者, exam_id, 题目 id, 变更 |
| 作答开始/提交/超时 | user_id, attempt_id, 时间 |

结构化 JSON 日志，用 `request_id` 关联前后端链路（前端已在 `http.ts` 加 `X-Request-Id`）。

---

## 12. 实施顺序与依赖

```
第 1 批（解锁前端开发，不破坏现有行为）
  B1  options 结构化          ← 前端 F2 依赖
  B2  成绩单标准答案/解析      ← 前端 F4 依赖
  B6  禁止 PUT 覆盖已引用题目   ← 前端 F5 依赖
  B4  count() 性能修复         ← 独立，可并行

第 2 批（完善前端功能）
  B5  考试题目补 programming   ← 前端 F4/F7 依赖
  B9  question_code/position 约束
  B10 upsert 幂等              ← 前端 F4 依赖
  B11 统一错误结构             ← 前端需同步改 errors.ts

第 3 批（扩展功能）
  B3  我的成绩 / 班级统计
  B8  考试列表附历史成绩

第 4 批（生产就绪）
  B7  刷新令牌 / HttpOnly Cookie
  B12 限流 / 审计日志
```

### 12.1 迁移脚本

B1、B2、B4、B5、B9、B10 **不需要数据库迁移**（均为响应层改动）。

B7 需要新表 `refresh_tokens`，Alembic 版本号 `daecc0bd4fbb` 之后：

```
revision = '<new_rev>'
down_revision = 'daecc0bd4fbb'
```

### 12.2 每批的验收清单

- [ ] `alembic check` 无新差异
- [ ] OpenAPI 快照对比，变更符合预期
- [ ] 现有接口契约**未被破坏**（B11 是唯一破坏性变更，需前后端同步发版）
- [ ] 对应后端单元测试通过
- [ ] `docs/design/FRONTEND_ARCH_PROPOSAL_v2.md` 与 `api/types.ts` 同步更新

---

## 13. 回归测试要求

后端需补充以下测试（当前项目无测试目录，建议引入 `pytest` + `httpx`）：

| 文件 | 覆盖 |
|---|---|
| `tests/test_auth.py` | 注册/登录/越权/me |
| `tests/test_questions.py` | CRUD、答案保护（学生看不到 answer）、tag 校验、PATCH 合并语义、**B6 引用保护** |
| `tests/test_exams.py` | CRUD、DRAFT/PUBLISHED 权限、组卷唯一性、发布 |
| `tests/test_attempts.py` | 开始/保存/提交/判分/超时/重复提交/并发保存、**B2 未提交不泄露答案** |
| `tests/test_content.py` | `parse_options` 的 fixture 集（与前端同源） |

**前端同源 fixture**：`frontend/src/utils/__fixtures__/content-cases.json`，与后端 `tests/fixtures/content-cases.json` 内容一致，由脚本校验一致性。

---

## 14. 风险与影响

| 风险 | 影响 | 对策 |
|---|---|---|
| B11 改变错误响应结构 | **破坏性**，旧前端解析失效 | 前后端同步发版；新解析器保留旧格式兼容分支 |
| B6 阻止 PUT | 现有管理端若用 PUT 会开始 409 | 迁移期前端编辑页**只发 PATCH**（B1 前置已定） |
| B7 改 Cookie | 影响 CSRF、跨域配置 | 分两步走；Step 1 只加刷新令牌，Step 2 才切 Cookie |
| `options` 结构化与 `content` 不同步 | 派生字段与原文不一致 | 解析器 fixture 双端一致；序列化时以 `content` 为准 |
| B2 泄露标准答案 | **安全风险** | 必须验证 `IN_PROGRESS` 不可达结果接口 |

---

## 15. 检查清单（每项修复完成前自查）

- [ ] 影响面已评估（是否破坏现有契约）
- [ ] 数据库迁移已写（如需要）且 `alembic upgrade head` 通过
- [ ] OpenAPI 已更新，与 `api/types.ts` 同步
- [ ] 错误码与文案与前端 `errors.ts` 映射表一致
- [ ] 权限校验覆盖三种角色（未登录 / 学生 / 管理员）
- [ ] 边界条件已测（空列表、超限、并发、越权）
- [ ] 回归测试通过
- [ ] 文档已更新（`PROJECT_STRUCTURE.md`、本文件、v2 方案）

# Test WebSite — 前端工程化架构设计方案 v2

> 版本：v2（**取代** `docs/design/archive/FRONTEND_ARCH_PROPOSAL_v1.md`）
> 日期：2026-11-09
> 后端基线：Phase 2 Step 3.2+（题库 / 考试 / 组卷 / 发布 / 作答 / 判分）
> 状态：**已定稿，作为后续所有前端开发的强制约束**

---

## 0. 文档效力

本文件是前端开发的**唯一契约**。后续所有前端 PR 必须遵守：

1. 目录分层与依赖方向不可违反（§4）
2. API 调用只能经 `src/api/`（§5）
3. 类型定义只能来自 `src/api/types.ts`，禁止在组件里内联后端字段类型（§6）
4. 新增页面必须挂载到 `src/router/`，并声明 `meta`（§7）
5. 后端契约变更必须先改 `src/api/types.ts` + 本文档，再改组件（§3）
6. 校验规则以**后端为准**，前端只做"提前拦截"，不得在前端放宽后端约束（§9）

违反上述任一条的代码不予合并。

---

## 1. 设计目标

| 目标 | 衡量指标 |
|---|---|
| 可维护 | 单个组件文件 ≤ 400 行；单文件函数复杂度 ≤ 10 |
| 可扩展 | 新增业务域只需新增 `api/<domain>.ts` + `stores/<domain>.ts` + `views/<domain>/`，不改动既有文件 |
| 可测 | 核心纯逻辑（判分镜像、content 解析、倒计时、答案归一化）单测覆盖率 ≥ 80% |
| 一致 | 错误提示、加载态、空态、按钮禁用态在全站表现统一 |
| 可观测 | 每个请求可追溯，统一错误码与链路 ID |
| 安全 | 学生端绝不渲染 `answer` / `explanation` / 私有测试用例；token 不落 `localStorage` |

**非目标（本期不做）**：Judge0 代码评测、实时通知、WebSocket、多租户、SSR、移动端深度适配。

---

## 2. 现状审计（已核实，非推测）

### 2.1 后端接口清单（OpenAPI 实测：19 个 path）

所有业务路由前缀 `/api`。

| # | 方法 | 路径 | 权限 | 请求要点 | 响应要点 |
|---|---|---|---|---|---|
| 1 | POST | `/api/auth/register` | 公开 | `{username, email, password}`；username 3-50 且 `^[a-zA-Z0-9_]+$`，password ≥8 | `UserOut` |
| 2 | POST | `/api/auth/login` | 公开 | `{username, password}` | `{access_token, token_type}` |
| 3 | GET | `/api/users/me` | 登录 | — | `UserOut` |
| 4 | GET | `/api/admin/overview` | admin | — | `{message, username}` |
| 5 | GET | `/api/tags` | 登录 | — | `TagOut[]` |
| 6 | POST | `/api/tags` | admin | `{name, category}` | `TagOut` |
| 7 | PUT | `/api/tags/{id}` | admin | `{name, category}` **全量** | `TagOut` |
| 8 | DELETE | `/api/tags/{id}` | admin | — | 204 |
| 9 | GET | `/api/questions` | 登录 | `page, page_size(≤100), type, difficulty, tag_id, keyword` | `Page<Question>` |
| 10 | POST | `/api/questions` | admin | `QuestionIn` | `QuestionAdmin` |
| 11 | GET | `/api/questions/{id}` | 登录 | — | `QuestionPublic` \| `QuestionAdmin` |
| 12 | PUT | `/api/questions/{id}` | admin | `QuestionIn` **全量替换** | `QuestionAdmin` |
| 13 | PATCH | `/api/questions/{id}` | admin | `QuestionPatch` **局部** | `QuestionAdmin` |
| 14 | DELETE | `/api/questions/{id}` | admin | — | 204 |
| 15 | GET | `/api/exams` | 登录 | `page, page_size, status, keyword` | `ExamPage` |
| 16 | POST | `/api/exams` | admin | `{title, description?, duration_minutes(1-1440)}` | `ExamOut` |
| 17 | GET | `/api/exams/{id}` | 登录 | 学生看不到 DRAFT（404） | `ExamOut` |
| 18 | PATCH | `/api/exams/{id}` | admin | `ExamPatch` | `ExamOut` |
| 19 | DELETE | `/api/exams/{id}` | admin | 仅 DRAFT | 204 |
| 20 | GET | `/api/exams/{id}/questions` | 登录 | — | `ExamQuestionList` |
| 21 | POST | `/api/exams/{id}/questions` | admin | `{question_id, position>0, score>0}` | `ExamQuestionItem` |
| 22 | PATCH | `/api/exams/{id}/questions/{qid}` | admin | `{position?, score?}` | `ExamQuestionItem` |
| 23 | DELETE | `/api/exams/{id}/questions/{qid}` | admin | — | 204 |
| 24 | POST | `/api/exams/{id}/publish` | admin | — | `{exam_id, title, status, question_count}` |
| 25 | POST | `/api/exams/{id}/attempts` | **student only**（admin 403） | — | `AttemptOut` |
| 26 | GET | `/api/attempts/{id}` | owner/admin | — | `AttemptDetail` |
| 27 | PUT | `/api/attempts/{id}/answers` | owner | `{exam_question_id, answer}` **单题** | `AnswerOut` |
| 28 | POST | `/api/attempts/{id}/submit` | owner | — | `ResultOut` |
| 29 | GET | `/api/attempts/{id}/result` | owner | IN_PROGRESS 时 409 | `ResultOut` |
| 30 | GET | `/health` | 公开 | — | `{status:"ok"}` |

### 2.2 已核实的关键契约细节（易错点）

> 以下均为**阅读源码确认**，非推断。前端必须逐条遵守。

- **C1** 题目选项内嵌在 `content` 文本，格式 `"题干\nA. 选项\nB. 选项"`。后端**无**结构化 `options` 字段。
- **C2** 答案格式：单选 `"C"` / 多选 `["A","C"]` / 判断 `true|false` / 填空 `string | string[]` / 编程 `null`。
- **C3** `GET /api/questions` 的 `items` 在 admin 下多 `answer`/`explanation`/`created_by`；学生端**不含**这些字段，且 `programming.test_cases` 只返回 `is_public=true` 的。
- **C4** `POST /api/questions` 校验：`tag_ids` 唯一正整数；题型与 `answer` 格式必须匹配；`PROGRAMMING` 必须带 `programming` 且 `answer` 必须为 `null`；非编程题带 `programming` → 422。
- **C5** `PATCH /api/questions/{id}`：`extra='forbid'`；`model_fields_set` 为空 → 422；`answer` 未提供则保持原值（因为 `answer: Any = None` 但用 `exclude_unset` 语义）。
- **C6** `PUT /api/questions/{id}` 会**删除并重建** `ProgrammingProblem` 与全部 `TestCase`（测试用例 ID 变化）。
- **C7** 考试组卷：`position` 在考试内唯一、`score > 0`、同一题不可重复加入；违反 → 409。
- **C8** 考试生命周期 `DRAFT → PUBLISHED`，仅 DRAFT 可改组卷/改元信息/删除；已发布 → 409。
- **C9** `publish` 在无题时返回 **400**（不是 409）。
- **C10** 作答生命周期 `IN_PROGRESS → SUBMITTED | TIMED_OUT`。**判分只在交卷时发生**；改答案会清空 `earned_score`/`is_correct`。
- **C11** 超时判定：`started_at + duration_minutes`，后端在 `save_answer` 与 `submit` 时惰性判定，**返回 409**。
- **C12** 编程题判分返回 `(None, None)`，`total_score` 只累加客观题。
- **C13** `submit` 会为**未作答的题补建** `answer=None` 的记录。
- **C14** `PUT /api/attempts/{id}/answers` 请求体是 `{exam_question_id, answer}`，**一次一题**，路径中无 question_id。
- **C15** `GET /api/attempts/{id}/result` 在 `IN_PROGRESS` 时 409。
- **C16** `attempt_answers.answer` 允许 `null`（表示未作答/清空）。
- **C17** `GET /api/exams` 的 `total` 用 `len(db.scalars(stmt).all())` 全量取行 —— **后端性能隐患**，需修复。
- **C18** `GET /api/questions/{id}` 的响应模型是 `QuestionAdmin | QuestionPublic` 联合类型，OpenAPI 表现为任一其一。

### 2.3 前端现状

```
frontend/src/
├── main.ts    # 5 行，仅挂载 App
└── App.vue    # 62 行，登录/注册 + 资料面板全部塞在一个文件
```

- 技术栈：Vue 3.5 + TS 5.5 + Element Plus 2.8 + Axios 1.7 + Vite 5.4
- **缺失**：vue-router、Pinia、测试框架、lint、SCSS、状态管理
- Node 实测 **v18.19.1**（`^20` 未满足，见 §10 风险 R1）
- `tsconfig.json` 无 `paths` 别名、无 `noUnusedLocals` 等严格项
- `vite.config.ts` 单行压缩格式，无 build 配置、无别名

**结论：前端是原型级，必须按 SPA 完整形态重建。**

---

## 3. 架构总览

### 3.1 分层与依赖方向（强制单向）

```
┌─────────────────────────────────────────────────────────┐
│ views/         路由级页面                                 │
│ components/    可复用 UI 组件                             │
├─────────────────────────────────────────────────────────┤
│ composables/   组合式函数（use*）                        │
├─────────────────────────────────────────────────────────┤
│ stores/        Pinia 状态                                 │
├─────────────────────────────────────────────────────────┤
│ api/           接口层（纯函数，无 Vue 依赖）              │
├─────────────────────────────────────────────────────────┤
│ utils/         纯函数工具（零依赖，必可单测）            │
│ types/         全局类型声明                              │
└─────────────────────────────────────────────────────────┘
```

**硬性规则**：

- `api/` **不得** import 任何 `.vue`、不得 import `stores/`
- `utils/` **不得** import 任何 Vue / axios / store，零外部依赖
- `stores/` **不得** import `views/`、`components/`
- `composables/` **不得** import `views/`
- `components/` **不得** 直接调用 `axios`，必须经 `api/`
- 循环依赖：任何 `import` 形成环 → 架构评审驳回

### 3.2 目录结构（最终形态）

```
frontend/
├── index.html
├── package.json
├── tsconfig.json              # 引用 tsconfig.node.json
├── tsconfig.node.json
├── vite.config.ts
├── .eslintrc.cjs              # ESLint 配置
├── .eslintignore
├── .prettierrc.json
├── .prettierignore
├── env.d.ts
├── index.html
└── src/
    ├── main.ts                # 入口：pinia → router → element-plus → css
    ├── App.vue                # 仅 <RouterView> + 全局 loading
    ├── api/
    │   ├── http.ts            # axios 实例 + 拦截器
    │   ├── errors.ts          # ApiError 归一化 + 中文错误映射
    │   ├── types.ts           # 与后端 schema 一一对应的 TS 类型
    │   ├── auth.ts
    │   ├── tags.ts
    │   ├── questions.ts
    │   ├── exams.ts
    │   └── attempts.ts
    ├── stores/
    │   ├── auth.ts
    │   ├── questionBank.ts
    │   ├── exam.ts
    │   └── attempt.ts
    ├── router/
    │   ├── index.ts           # 路由表
    │   ├── routes.ts          # 路由常量（meta 定义）
    │   └── guards.ts          # 认证/角色守卫
    ├── layouts/
    │   ├── BlankLayout.vue
    │   └── MainLayout.vue
    ├── views/
    │   ├── auth/{Login,Register}.vue
    │   ├── student/
    │   │   ├── QuestionBank.vue
    │   │   ├── QuestionDetail.vue
    │   │   ├── ExamList.vue
    │   │   ├── ExamDetail.vue
    │   │   ├── AttemptRunner.vue
    │   │   └── AttemptResult.vue
    │   ├── admin/
    │   │   ├── Dashboard.vue
    │   │   ├── QuestionList.vue
    │   │   ├── QuestionEditor.vue
    │   │   ├── TagManager.vue
    │   │   ├── ExamList.vue
    │   │   └── ExamEditor.vue
    │   └── error/{Forbidden,NotFound}.vue
    ├── components/
    │   ├── question/
    │   │   ├── QuestionCard.vue
    │   │   ├── QuestionContent.vue
    │   │   ├── QuestionFilterBar.vue
    │   │   └── OptionList.vue
    │   ├── exam/
    │   │   ├── ExamQuestionPicker.vue
    │   │   └── ExamQuestionTable.vue
    │   └── attempt/
    │       ├── AnswerSingleChoice.vue
    │       ├── AnswerMultipleChoice.vue
    │       ├── AnswerTrueFalse.vue
    │       ├── AnswerFillBlank.vue
    │       ├── AnswerProgramming.vue
    │       ├── ExamTimer.vue
    │       └── QuestionNavigator.vue
    ├── composables/
    │   ├── usePagination.ts
    │   ├── useExamCountdown.ts
    │   ├── useAnswerDraft.ts
    │   ├── useAsyncState.ts
    │   └── usePermission.ts
    ├── utils/
    │   ├── content.ts         # ★ content 解析器
    │   ├── questionType.ts
    │   ├── grading.ts         # ★ 判分镜像（与后端一致）
    │   ├── validation.ts      # ★ 校验镜像（与后端 model_validator 一致）
    │   ├── format.ts
    │   └── storage.ts         # token 存取
    ├── styles/
    │   ├── index.scss
    │   ├── variables.scss
    │   └── element-override.scss
    └── types/
        └── global.d.ts
```

---

## 4. 技术选型

| 关注点 | 选择 | 理由 | 版本 |
|---|---|---|---|
| 路由 | vue-router 4 | 多页面必需 | ^4.4 |
| 状态 | Pinia 2 | 三块状态 + setup 语法风格一致 | ^2.2 |
| 请求 | Axios 实例 | 已有，抽 `http.ts` 统一拦截 | ^1.7 |
| 类型 | 手写 TS + `api/types.ts` | 后端已稳定；用 `openapi-typescript` 生成的收益低于维护成本 | — |
| UI | Element Plus | 保持一致，不引第二套 | ^2.8 |
| 样式 | SCSS + CSS 变量 | Element Plus 变量覆盖 | ^1.80 |
| 代码检查 | ESLint + Prettier | 必须 | ^8.57 / ^3.3 |
| 测试 | Vitest + @vue/test-utils | 核心纯逻辑单测 | ^2.1 |
| 路径别名 | `@/` → `src/` | 消除深层相对路径 | — |

**明确不引入**：Tailwind、Pinia 持久化插件、Axios 缓存库、图表库、富文本编辑器、状态机库。

---

## 5. 接口层设计

### 5.1 `api/http.ts`

```ts
import axios, { type AxiosInstance, type AxiosRequestConfig } from 'axios'

export const http: AxiosInstance = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL ?? '/api',
  timeout: 15000,
})

// 请求拦截：注入 token
http.interceptors.request.use((cfg) => {
  const token = storage.getToken()
  if (token) {
    cfg.headers.Authorization = `Bearer ${token}`
  }
  cfg.headers['X-Request-Id'] = crypto.randomUUID()
  return cfg
})

// 响应拦截：直接返回 data，错误归一化
http.interceptors.response.use(
  (res) => res.data,
  (err) => Promise.reject(normalizeError(err)),
)
```

**要点**：

- `baseURL` 走 `/api`（开发期 Vite 代理），生产用 `VITE_API_BASE_URL` 环境变量覆盖。
- **401 处理**：拦截器不直接 `import router`（会造成循环依赖）。改为派发自定义事件：

```ts
// api/http.ts
export const AUTH_EXPIRED_EVENT = 'app:auth-expired'
window.dispatchEvent(new CustomEvent(AUTH_EXPIRED_EVENT))
```

  由 `main.ts` 统一监听并跳登录页。这是**唯一**允许的「拦截器 → 路由」通道。

- **超时 15s**：考试保存答案用 8s（更短，快速反馈失败）。

### 5.2 `api/errors.ts`

统一错误模型：

```ts
export class ApiError extends Error {
  constructor(
    public readonly status: number,
    public readonly code: string,
    public readonly message: string,   // 可直接展示给用户的中文文案
    public readonly details?: unknown,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}
```

**中文错误映射表**（后端 `detail` 为英文，前端映射）：

| 状态 | 场景 | 展示文案 |
|---|---|---|
| 401 | token 失效 / 凭证错误 | 登录已过期，请重新登录 |
| 401 | 登录失败 | 用户名或密码错误 |
| 403 | 学生访问管理端 / admin 开始考试 | 没有权限执行该操作 |
| 404 | 资源不存在 / 学生探测草稿 | 资源不存在或已被删除 |
| 409 | 考试已发布不可改 | 考试已发布，不能再修改 |
| 409 | 组卷重复题 / position 冲突 | 题目重复或序号已被占用 |
| 409 | 时间到 | 考试时间已结束 |
| 409 | 作答已结束 | 本次作答已结束，无法继续作答 |
| 409 | 结果未提交 | 请先交卷再查看成绩 |
| 409 | 题目已被考试引用 | 该题目已被考试引用，无法删除 |
| 400 | 发布空考试 | 考试没有题目，无法发布 |
| 422 | 参数校验失败 | 表单校验未通过，请检查输入 |
| 500 | 服务端异常 | 服务器开小差了，请稍后再试 |
| 网络 | 超时/断网 | 网络连接失败，请检查网络 |

映射未命中时回退后端 `detail` 原文（不丢失信息）。**前端不吞错误**，必须把 `message` 呈现给用户。

### 5.3 `api/` 各域模块职责

每个模块只导出具名 async 函数，**不导出 axios 实例**。

```ts
// api/questions.ts
export const listQuestions = (params: QuestionQuery): Promise<Page<Question>> =>
  http.get('/questions', { params })

export const getQuestion = (id: number): Promise<Question> =>
  http.get(`/questions/${id}`)

export const createQuestion = (payload: QuestionInput): Promise<Question> =>
  http.post('/questions', payload)

export const updateQuestion = (id: number, payload: QuestionInput): Promise<Question> =>
  http.put(`/questions/${id}`, payload)

// PATCH 只提交变更字段
export const patchQuestion = (id: number, payload: QuestionPatch): Promise<Question> =>
  http.patch(`/questions/${id}`, payload)
```

**约定**：删除用 `http.delete` 且后端返回 204，拦截器已返回 `undefined`，调用方需处理空返回。

---

## 6. 类型层设计

`api/types.ts` 是后端 schema 的**唯一镜像**。命名规则：后端 `XxxIn` → `XxxInput`，`XxxOut` → `Xxx`，`XxxPatch` → `XxxPatch`。

```ts
export type QuestionType =
  | 'SINGLE_CHOICE'
  | 'MULTIPLE_CHOICE'
  | 'TRUE_FALSE'
  | 'FILL_BLANK'
  | 'PROGRAMMING'

export type Difficulty = 'EASY' | 'MEDIUM' | 'HARD'
export type ExamStatus = 'DRAFT' | 'PUBLISHED'
export type AttemptStatus = 'IN_PROGRESS' | 'SUBMITTED' | 'TIMED_OUT'
export type UserRole = 'admin' | 'student'

/** 题目可选内容（按题型收窄） */
export interface ChoiceOption {
  key: string
  text: string
}

/** 后端无结构化 options，前端由 content 解析得到 */
export interface ParsedContent {
  stem: string
  options: ChoiceOption[]
}

export interface TestCase {
  id: number
  input_data: string
  expected_output: string
  is_public: boolean
  score: number
}

export interface ProgrammingConfig {
  id: number
  allowed_languages: string[]
  time_limit_ms: number
  memory_limit_kb: number
  test_cases: TestCase[]
}

export interface Tag {
  id: number
  name: string
  category: string | null
}

export interface QuestionBase {
  id: number
  question_code: string
  type: QuestionType
  title: string
  content: string
  difficulty: Difficulty
  created_at: string
  tags: Tag[]
  programming: ProgrammingConfig | null
}

/** 学生可见 */
export interface QuestionPublic extends QuestionBase {}

/** 管理员可见 */
export interface QuestionAdmin extends QuestionBase {
  answer: AnswerValue
  explanation: string | null
  created_by: number
}

/** 列表接口返回联合类型 */
export type Question = QuestionPublic | QuestionAdmin

export type AnswerValue = string | string[] | boolean | number | null

export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface Exam {
  id: number
  title: string
  description: string | null
  duration_minutes: number
  status: ExamStatus
  created_by: number
  created_at: string
}

export interface ExamPage {
  items: Exam[]
  total: number
  page: number
  page_size: number
}

export interface ExamQuestionItem {
  question_id: number
  question_code: string
  type: QuestionType
  title: string
  content: string
  difficulty: Difficulty
  position: number
  score: number
}

export interface ExamQuestionList {
  exam_id: number
  items: ExamQuestionItem[]
  total_questions: number
  total_score: number
}

export interface Attempt {
  id: number
  exam_id: number
  status: AttemptStatus
  started_at: string
  submitted_at: string | null
  total_score: number | null
  max_score: number
}

export interface AttemptAnswer {
  exam_question_id: number
  answer: AnswerValue
  earned_score: number | null
  is_correct: boolean | null
}

export interface AttemptDetail {
  attempt: Attempt
  answers: AttemptAnswer[]
}

export interface ResultAnswer {
  exam_question_id: number
  position: number
  title: string
  type: QuestionType
  answer: AnswerValue
  earned_score: number | null
  is_correct: boolean | null
}

export interface ExamResult {
  attempt_id: number
  exam_id: number
  status: AttemptStatus
  total_score: number | null
  max_score: number
  submitted_at: string | null
  answers: ResultAnswer[]
}
```

**类型守卫**（放 `api/types.ts` 或 `utils/`）：

```ts
export function isAdminQuestion(q: Question): q is QuestionAdmin {
  return 'answer' in q
}
```

学生端渲染前必须用守卫剥离敏感字段，**双保险**。

---

## 7. 状态层设计（Pinia）

### 7.1 `stores/auth.ts`

```ts
export const useAuthStore = defineStore('auth', () => {
  const token = ref<string | null>(null)
  const user = ref<User | null>(null)
  const initialized = ref(false)   // 会话恢复是否完成

  const isAuthenticated = computed(() => !!token.value && !!user.value)
  const role = computed(() => user.value?.role ?? null)
  const isAdmin = computed(() => role.value === 'admin')

  async function login(username: string, password: string) { ... }
  async function register(...) { ... }
  async function restoreSession() { ... }   // 启动时调用
  function clear() { ... }
})
```

- token 存 `sessionStorage`（键 `ts_access_token`），**禁止 `localStorage`**。
- `restoreSession()`：读 token → `GET /users/me` → 成功写 store，失败清空。**必须等待完成后再放行路由**（见 §8）。
- `clear()` 同时清 `sessionStorage` 与内存。

### 7.2 `stores/questionBank.ts`

- `filters: { type, difficulty, tag_id, keyword }`
- `items / total / page / page_size`
- `loading / error`
- `fetchList()`、`fetchDetail(id)`、`questionCache: Map<number, Question>`
- **缓存策略**：详情缓存 5 分钟（TTL），列表不缓存（数据易变）。

### 7.3 `stores/exam.ts`

- 管理员：列表（按 status 筛选）、详情、组卷编辑态（`examQuestions: ExamQuestionItem[]`）
- 组卷编辑态**独立于**列表缓存，避免编辑污染列表。

### 7.4 `stores/attempt.ts` ★ 核心

```ts
export const useAttemptStore = defineStore('attempt', () => {
  const attempt = ref<Attempt | null>(null)
  const exam = ref<Exam | null>(null)
  const questions = ref<ExamQuestionItem[]>([])
  const answers = ref<Record<number, AnswerValue>>({})   // exam_question_id -> answer
  const currentIndex = ref(0)
  const saveStatus = ref<'idle' | 'saving' | 'saved' | 'error'>('idle')
  const unsavedIds = ref<Set<number>>(new Set())

  // 本地草稿兜底
  const draftKey = computed(() => `ts_draft_${attempt.value?.id}`)
})
```

---

## 8. 路由与权限设计

### 8.1 路由表

| 路径 | 组件 | meta |
|---|---|---|
| `/login` | `auth/Login` | `blank`, `public` |
| `/register` | `auth/Register` | `blank`, `public` |
| `/` | `MainLayout` | `requiresAuth` |
| `/questions` | `student/QuestionBank` | `requiresAuth`, title `题库` |
| `/questions/:id` | `student/QuestionDetail` | `requiresAuth`, title `题目详情` |
| `/exams` | `student/ExamList` | `requiresAuth`, title `考试` |
| `/exams/:id` | `student/ExamDetail` | `requiresAuth`, title `考试详情` |
| `/attempts/:id` | `student/AttemptRunner` | `requiresAuth`, `roles: ['student']` |
| `/attempts/:id/result` | `student/AttemptResult` | `requiresAuth` |
| `/admin` | `admin/Dashboard` | `requiresAuth`, `roles: ['admin']` |
| `/admin/questions` | `admin/QuestionList` | `requiresAuth`, `roles: ['admin']` |
| `/admin/questions/new` | `admin/QuestionEditor` | `requiresAuth`, `roles: ['admin']` |
| `/admin/questions/:id/edit` | `admin/QuestionEditor` | `requiresAuth`, `roles: ['admin']` |
| `/admin/tags` | `admin/TagManager` | `requiresAuth`, `roles: ['admin']` |
| `/admin/exams` | `admin/ExamList` | `requiresAuth`, `roles: ['admin']` |
| `/admin/exams/new` | `admin/ExamEditor` | `requiresAuth`, `roles: ['admin']` |
| `/admin/exams/:id/edit` | `admin/ExamEditor` | `requiresAuth`, `roles: ['admin']` |
| `/403` | `error/Forbidden` | `public` |
| `/:pathMatch(.*)*` | `error/NotFound` | `public` |

> **注意**：`/attempts/:id` 限 `student`，因为后端 `start_attempt` 对 admin 返回 403，admin 不应进入答题页。

### 8.2 守卫逻辑

```ts
router.beforeEach(async (to) => {
  const auth = useAuthStore()

  // 1. 会话尚未恢复 → 先恢复（避免受保护内容闪现）
  if (!auth.initialized) {
    await auth.restoreSession()
  }

  // 2. 已登录访问登录/注册页 → 回首页
  if (to.meta.public && auth.isAuthenticated && to.path === '/login') {
    return { path: '/' }
  }

  // 3. 受保护路由未登录 → 跳登录并带 redirect
  if (to.meta.requiresAuth && !auth.isAuthenticated) {
    return { path: '/login', query: { redirect: to.fullPath } }
  }

  // 4. 角色不符 → 403
  const roles = to.meta.roles as UserRole[] | undefined
  if (roles && !roles.includes(auth.role!)) {
    return { path: '/403' }
  }

  // 5. 设置标题
  document.title = to.meta.title ? `${to.meta.title} · Test WebSite` : 'Test WebSite'
  return true
})
```

**安全说明**：前端守卫只是 UX 层，**不是安全边界**。后端已强制角色隔离。

---

## 9. 核心业务模块设计

### 9.1 content 解析器 `utils/content.ts` ★

后端选项内嵌在 `content`，需前端解析（C1）。

```ts
export function parseQuestionContent(content: string): ParsedContent {
  // 逐行匹配 /^\s*([A-Z])[.、．)）]\s*(.*)$/
  // 匹配行之前 = stem，连续匹配行 = options
  // 无匹配 → { stem: content, options: [] }
}
```

**规则**：

- 匹配正则：`/^\s*([A-Z])\s*[.．、)）]\s*(.*)$/`
- 至少 2 个选项行才认定为选择题（避免题干中的单字母行被误判）
- 选项 key 保留大写
- 未匹配的尾部内容追加到 stem
- 填空题：`stem` 中的 `____`（4+ 下划线）作为占位标记

**必须单测**（≥10 个用例）：正常 4 选项、中文标点 `A、` `A．`、题干含单字母行、无选项、选项行不连续、含代码块、空内容。

### 9.2 判分镜像 `utils/grading.ts` ★

与后端 `attempt_routes.grade_answer` **逐条对齐**（C12）：

```ts
export function isAnswerCorrect(
  type: QuestionType,
  expected: AnswerValue,
  submitted: AnswerValue,
): boolean | null {
  switch (type) {
    case 'SINGLE_CHOICE':
      // 后端：strip + casefold 比较字符串
    case 'MULTIPLE_CHOICE':
      // 后端：集合比较（strip + casefold）
    case 'TRUE_FALSE':
      // 后端：严格布尔相等
    case 'FILL_BLANK':
      // 后端：submitted 必须是 string；expected 数组取任一匹配
    case 'PROGRAMMING':
      return null   // 未接入 Judge0
  }
}
```

**用途**：仅用于**管理员端预览判分**与单元测试，**不用于**学生端显示对错（权威在后端交卷时判定）。

### 9.3 校验镜像 `utils/validation.ts` ★

把后端 `QuestionIn.check_question`（C4）逐条移植为 TS 校验函数，提交前调用，避免往返 422。

```ts
export function validateQuestionInput(input: QuestionInput): string[] {
  const errors: string[] = []
  // tag_ids 唯一正整数
  // SINGLE_CHOICE → answer 非空字符串
  // MULTIPLE_CHOICE → answer 非空字符串数组且唯一
  // TRUE_FALSE → answer 是 boolean
  // FILL_BLANK → answer 是非空 string 或非空 string[]
  // PROGRAMMING → programming 必填 且 answer === null
  // 非 PROGRAMMING → programming 必须为 null
  return errors
}
```

### 9.4 题目编辑器（管理员）★ 复杂度最高

**保存策略**：

| 场景 | 方法 | 载荷 |
|---|---|---|
| 新建 | `POST /questions` | 完整 `QuestionInput` |
| 编辑 | `PATCH /questions/{id}` | **仅变更字段**（对比原值，diff 后提交） |

> **禁止**在编辑场景使用 `PUT`：它会重建 `ProgrammingProblem` 与全部 `TestCase`（C6），导致测试用例 ID 变化、且私有用例数据有丢失风险。

**按题型动态表单**：

| 题型 | 表单 | answer 字段 | programming |
|---|---|---|---|
| SINGLE_CHOICE | 题干 + 选项列表 | 单选 `el-select` 选 key | — |
| MULTIPLE_CHOICE | 题干 + 选项列表 | 多选 `el-select` | — |
| TRUE_FALSE | 题干 | 固定 true/false | — |
| FILL_BLANK | 题干 + 填空提示 | 文本/数组 | — |
| PROGRAMMING | 题面 + 语言多选 + 时限/内存 + 用例表 | `null`（只读） | 必填 |

**选项回写**：选项列表 → `content` 文本（`stem\nA. xxx\nB. yyy`），并与 `answer` 的 key 保持一致。

**测试用例表**：多行增删、`is_public` 开关（**公开用例会下发学生端**，需显式风险提示）、`score` 非负。

**题目删除**：409 → 提示「该题目已被考试引用，无法删除」。

### 9.5 考试管理（管理员）

- 列表：状态筛选（DRAFT/PUBLISHED）+ 关键词 + 分页
- 编辑器：标题、描述、时长（1-1440 分钟）、组卷区
- 组卷区：左侧选题器（复用题库筛选）+ 右侧已选题表格（改 position / score / 移除）
- **前端校验**：position 在考试内唯一、score > 0、同一题不可重复（与 C7 一致）
- 发布：确认弹窗 → `POST /publish`；400（空考试）与 409（已发布）分别提示

### 9.6 答题页 `AttemptRunner.vue` ★ 价值核心

**进入流程**：

```
1. 路由 /attempts/:id
2. GET /api/exams/{exam_id}/questions      → 题目列表（含 position/score）
   GET /api/attempts/{attempt_id}          → 已保存答案
   GET /api/exams/{exam_id}                → 考试元信息（duration_minutes）
3. 合并服务端答案 → 本地 answers 真相源
```

> **注意**：`AttemptOut` 不含 `duration_minutes`，必须额外 `GET /api/exams/{exam_id}` 取时长。

**布局**：

```
┌──────────────────────────────────────────────┐
│ 考试标题 | ⏱ 59:32 | ●已保存 | [交卷]          │
├────────────┬─────────────────────────────────┤
│ 答题卡       │  第 3 题 / 共 20 题 / 5 分      │
│ ① ● ② ●     │  [题干]                         │
│ ③ ◉ ④ ○     │  ○ A. xxx                       │
│ ⑤ ○ ...     │  [上一题] [下一题]               │
└────────────┴─────────────────────────────────┘
```

**答案保存策略**（三层保障）：

| 层 | 时机 | 行为 |
|---|---|---|
| L1 立即 | 切题 / 切页 / 交卷前 | `flush()` 立即保存当前题 |
| L2 防抖 | 选项变更后 800ms | 防抖保存 |
| L3 兜底 | 每次变更 | 写 `localStorage` 草稿（key `ts_draft_{attemptId}`） |

- 保存失败 → `unsavedIds` 加标记，答题卡红点 + 顶部「保存失败，点击重试」
- 刷新页面 → L3 草稿 + 服务端答案**合并**（服务端优先，草稿仅补服务端没有的）
- 交卷前 → `flush()` 全部 → 若仍有失败，阻止交卷并提示

**倒计时** `useExamCountdown`：

```ts
const remaining = ref(0)
// deadline = started_at + duration_minutes
// 每秒 tick；visibilitychange 恢复时重新校准
```

- 到 0 → 自动 `POST /submit`（后端判为 `TIMED_OUT`，C11）
- **前端倒计时仅是 UI 提示**，权威在后端
- 遇 409「考试时间已结束」→ 停止计时 → 拉取结果页

**交卷确认**：二次确认弹窗，展示「已答 N / 共 M 题，未答题计 0 分」。

### 9.7 成绩单 `AttemptResult.vue`

- 顶部：总分 / 满分 / 状态 / 交卷时间
- **编程题标注「待评测」**，不计入总分（前端需显式说明 `total_score` 仅为客观题得分）
- 表格：题号、题型、标题、我的答案、得分、对错
- **缺口**：无 `explanation` 与标准答案 → 见后端修复 B2

### 9.8 编程题占位

`AnswerProgramming.vue`：代码编辑 textarea + 语言选择 + 「评测服务尚未接入」提示 + 「本地保存草稿」。不提交到后端（后端 `grade_answer` 返回 null）。

---

## 10. 样式与主题

- SCSS 变量集中在 `styles/variables.scss`，Element Plus 变量覆盖在 `element-override.scss`
- 统一间距刻度：`4 / 8 / 12 / 16 / 24 / 32`
- 统一圆角：`6px`（控件） / `10px`（卡片）
- 颜色：主色 `#409eff`（Element Plus 默认），语义色沿用 `--el-color-success/danger/warning`
- **深色主题**：本期不做，但变量层已预留（所有颜色走 CSS 变量）

---

## 11. 质量门禁

### 11.1 提交前检查

```bash
npm run lint        # ESLint，0 error
npm run typecheck   # vue-tsc --noEmit，0 error
npm run test        # Vitest，全部通过
npm run build       # 类型检查 + 生产构建
```

### 11.2 ESLint 规则（强制）

- `@typescript-eslint/no-explicit-any`: **error**
- `@typescript-eslint/consistent-type-imports`: **error**（必须 `import type`）
- `vue/multi-word-component-names`: **error**（组件名 ≥2 词）
- `vue/no-mutating-props`: **error**
- `import/no-cycle`: **error**（循环依赖）
- `import/order`: warn（分组顺序：builtin → external → internal → parent → sibling）
- `no-console`: warn（`console.error` 除外）

### 11.3 Prettier

- `semi: false`、`singleQuote: true`、`printWidth: 100`、`trailingComma: 'all'`
- `arrowParens: 'always'`

---

## 12. 测试策略

| 层 | 范围 | 要求 |
|---|---|---|
| 单元（必做） | `utils/content.ts`、`utils/grading.ts`、`utils/validation.ts`、`useExamCountdown` | 覆盖率 ≥ 80% |
| 单元（选做） | `utils/format.ts`、`api/errors.ts` | 关键分支覆盖 |
| 组件 | `QuestionContent`、`OptionList` | 每类题型渲染正确 |
| 集成 | 登录流程、答题保存流程 | 需后端可运行；本期用 mock |

**契约测试**：后端 `openapi.json` 与 `api/types.ts` 的一致性检查，人工核对（建议后续用 `openapi-typescript` 自动生成再 diff）。

---

## 13. 实施路线（阶段化，每阶段可独立验收）

| 阶段 | 内容 | 验收标准 |
|---|---|---|
| **F0** | 本文档 + ESLint/Prettier/Vitest 配置 + `env.d.ts` + 别名 | `npm run lint` 通过 |
| **F1 基建** | `api/`（http/errors/types + 各域模块）、`stores/auth`、`router` + 守卫、`MainLayout`/`BlankLayout`、全局样式、`utils/storage` | 可登录/登出；未登录跳转正确；admin/student 分流正确；刷新不丢会话 |
| **F2 题库读** | `usePagination`、`stores/questionBank`、`utils/content`、题库列表/详情、content 解析器 + 单测 | 筛选/分页/渲染正确；学生端不出现答案与解析 |
| **F3 考试读** | `stores/exam`、考试列表/详情 | 学生只看已发布；显示题数/总分/时长 |
| **F4 答题闭环** ★ | `stores/attempt`、`useExamCountdown`、`useAnswerDraft`、答题页 + 5 个答题器 + 答题卡 + 倒计时、成绩单 | 刷新不丢答案；超时自动交卷；交卷得分正确；保存失败可重试 |
| **F5 管理端-题库** | 题目列表/编辑器（5 题型动态表单）、标签管理、`utils/validation` | 前端校验与后端一致（无 422 往返）；用例可见性可控 |
| **F6 管理端-考试** | 考试列表/编辑器、组卷、发布 | position 唯一性提示；发布后只读 |
| **F7 编程题占位** | 编程答题器 UI、语言选择、代码区 | 明确提示未接入 |
| **F8 收口** | 空态/错误态/响应式、无障碍、bundle 分析 | `build` 通过；lint 0 error；关键页单测通过 |

**建议顺序**：F0 → F1 → F2 → F4 → F3 → F5 → F6 → F7 → F8（F4 是价值核心，优先于 F3）。

---

## 14. 风险登记

| # | 风险 | 等级 | 对策 |
|---|---|---|---|
| R1 | Node 实测 v18.19.1，低于要求的 v20；Vite 5 支持 Node 18，但部分依赖将要求 20 | 中 | 升级 Node 至 20 LTS；或锁定依赖版本 |
| R2 | `content` 解析器依赖隐式格式约定 | 高 | 后端补结构化 `options`（B1）；解析器保留为回退 + 单测 |
| R3 | 已发布考试引用的题目被 PUT 全量替换，影响进行中/历史作答 | 高 | 后端：题目被已发布考试引用时禁止 PUT；前端编辑一律走 PATCH |
| R4 | 前端倒计时与后端判定漂移 | 中 | 前端仅提示；409 时接管并跳转结果页 |
| R5 | 编程题未接入 Judge0，分数语义不完整 | 中 | UI 显式标注「待评测」；总分注明「客观题得分」 |
| R6 | 频繁保存导致请求风暴 | 中 | 防抖 + 立即 flush + 失败重试；本地草稿兜底 |
| R7 | 无刷新令牌，token 60 分钟过期 | 中 | 后端：引入刷新令牌 + HttpOnly Cookie；前端：B2 修复后接入 |
| R8 | 后端 `GET /api/exams` 的 `total` 全量取行 | 中 | 后端改为 `count()`（B4） |
| R9 | 前端校验与后端规则漂移 | 中 | `utils/validation.ts` 逐条镜像 + 单测对齐 |
| R10 | 提交/考试中途网络失败 | 中 | 草稿兜底 + 重试 + 明确「未保存」标记 |

---

## 15. 决策记录（已定稿，无需再确认）

| 决策点 | 结论 | 理由 |
|---|---|---|
| 引入 vue-router + Pinia | ✅ 是 | 当前零路由零状态，无法支撑多页面 |
| 引入 Vitest | ✅ 是 | 核心纯逻辑必须有回归保护 |
| SCSS + Element Plus 变量覆盖 | ✅ 是 | 保持 UI 一致，避免第二套体系 |
| 深色主题 | ❌ 本期不做 | 变量层已预留 |
| 「我的考试/成绩历史」 | ⏸ 依赖后端 B3 | 后端先补接口 |
| 管理员查看学生作答 | ⏸ 依赖后端 B3 | 本期不做 |
| 编程题 | 占位 UI | 等 Judge0 |
| 答题页布局 | 左侧答题卡 + 右侧单题 | 20+ 题时效率更高 |
| 答案保存时机 | 切题立即 + 防抖自动 + 草稿兜底 | 三层保障防丢答案 |
| 界面语言 | 全中文 | 后端 detail 英文 → 前端映射表 |
| 编辑题目用 PATCH 不用 PUT | ✅ 强制 | 避免重建测试用例 |

---

## 附录 A：后端修复需求（详见 `docs/design/BACKEND_REMEDIATION_PLAN.md`）

| 编号 | 需求 | 优先级 | 前端影响 |
|---|---|---|---|
| B1 | 题目响应新增结构化 `options: {key,text}[]` | P0 | 消除 content 解析器（R2） |
| B2 | 成绩单 `ResultAnswer` 增加 `correct_answer` 与 `explanation` | P0 | 成绩单可展示解析 |
| B3 | 新增「我的作答记录」「管理员查看作答」接口 | P1 | 成绩历史、班级统计 |
| B4 | `GET /api/exams` 的 `total` 改用 `count()` | P1 | 性能（R8） |
| B5 | 考试题目接口补 `programming` 配置（仅公开用例） | P1 | 答题页可渲染编程题参数 |
| B6 | 题目被已发布考试引用时禁止 PUT 全量替换 | P0 | 消除 R3 |
| B7 | 引入刷新令牌 / HttpOnly Cookie | P2 | 消除 R7 |
| B8 | 新增「考试列表含我的最好成绩」聚合字段 | P2 | 考试列表显示历史成绩 |

## 附录 B：常用命令

```bash
cd frontend
npm run dev         # 开发服务器 :5173
npm run lint        # ESLint
npm run lint:fix   # ESLint --fix
npm run typecheck   # vue-tsc --noEmit
npm run test        # Vitest
npm run test:watch  # Vitest watch
npm run build       # 类型检查 + 生产构建
npm run preview     # 预览构建产物
```

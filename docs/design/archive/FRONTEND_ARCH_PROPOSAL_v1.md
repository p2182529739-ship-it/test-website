# Test WebSite — 前端架构设计方案 v1（待评审，尚未动工）

> 日期：2026-11-07 ｜ 对应后端版本：Phase 2 Step 3.2+（考试 / 组卷 / 作答，工作区未提交）
> 本文仅为设计提案，所有决策点需确认后才开始编码。

---

## 0. 备份说明

- 目标：在 `/` 根目录拷贝副本 → **未成功**（`/` 仅有 root 可写，权限不足）。
- 实际副本位置：`/home/china/test-website-backup-20261107`（`cp -a` 完整副本，309M，含 `.venv` 与 `node_modules`）。
- 建议：改用 `tar --exclude=.venv --exclude=node_modules` 做轻量快照，或由有 root 权限的账号执行 `cp -a ... /`。

---

## 1. 系统性结构分析

### 1.1 后端现状（已建成能力）

| 域 | 表 | 关键接口 |
|---|---|---|
| 认证/RBAC | `users` | `POST /api/auth/register`、`POST /api/auth/login`、`GET /api/users/me`、`GET /api/admin/overview` |
| 题库 | `questions` `tags` `question_tags` `programming_problems` `test_cases` | `GET/POST/PUT/PATCH/DELETE /api/questions`、`/api/tags` |
| 考试 | `exams` `exam_questions` | `GET/POST /api/exams`、`GET/PATCH/DELETE /api/exams/{id}`、`/api/exams/{id}/questions`、`/publish` |
| 作答 | `exam_attempts` `attempt_answers` | `POST /api/exams/{id}/attempts`、`GET/PUT /api/attempts/{id}`、`POST /api/attempts/{id}/submit`、`GET /api/attempts/{id}/result` |

共 30 个接口（含 `/health`）。鉴权为 `Bearer JWT`，token 由前端存入 `sessionStorage`，无刷新令牌。

### 1.2 核心业务规则（前端必须遵守）

1. **角色二分**：`admin` / `student`。后端已强制隔离——学生看不到草稿考试，看不到 `answer`、`explanation`、`created_by`，看不到非 public 测试用例。
2. **题目选项不独立成表**：选项文本内嵌在 `content` 里，格式为 `"题干\nA. 选项一\nB. 选项二"`。答案格式：单选 `"C"`、多选 `["A","C"]`、判断 `true/false`、填空字符串或字符串数组、编程题 `null`。
3. **考试生命周期**：`DRAFT → PUBLISHED`，只有 DRAFT 可改组卷/改元信息/删除。已发布后不能再改。
4. **作答生命周期**：`IN_PROGRESS → SUBMITTED | TIMED_OUT`。答题中改答案会清空 `earned_score/is_correct`（判分只在交卷时发生）。
5. **时限**：以 `started_at + duration_minutes` 为准，后端在保存答案时惰性判定超时。前端需本地倒计时，但**不能**把前端超时当权威。
6. **编程题未接入 Judge0**：`grade_answer()` 返回 `(None, None)`，编程题得分恒为 null。产出 `total_score` 只累加非编程题。
7. **题目被考试引用时禁止删除**；`PUT /questions/{id}` 是全量替换会重建测试用例 ID。

### 1.3 已识别的后端缺口（影响前端设计，需决策）

| # | 缺口 | 影响 |
|---|---|---|
| G1 | 考试答题页没有"取考试题目列表（含编程题配置）"的接口。`GET /api/exams/{id}/questions` 返回的 `ExamQuestionItem` **不含 `programming` 字段**，也不含 `allowed_languages` / `time_limit_ms` / `memory_limit_kb` | 学生端无法在考试中渲染编程题编辑器，需要后端补字段或新增接口 |
| G2 | 成绩单 `ResultAnswer` **不含 `explanation`** 和标准答案 | 交卷后无法展示解析/正确答案 |
| G3 | 无"我的考试列表 / 我的作答记录"接口 | 学生端无从得知自己考过什么 |
| G4 | 无题目 `content` 的结构化选项字段 | 前端必须写 content 解析器（脆弱，见 §4.3） |
| G5 | `PUT /api/attempts/{id}/answers` 为批量保存接口，路径不含 question_id | 与 PROJECT_STRUCTURE.md §3.4 中"保存答案 `/answers/{question_id}`"表述不一致，以代码为准 |
| G6 | 无题目快照/版本化 | 考试进行中题目被 PUT 会影响进行中的作答 |

### 1.4 前端现状

```
frontend/src/
├── main.ts    # 仅注册 Element Plus + 挂载 App
└── App.vue    # 登录/注册 + 资料面板（单文件塞了登录态、请求、样式）
```

技术栈：Vue 3.5 + TS 5.5 + Element Plus 2.8 + Axios 1.7 + Vite 5.4。**没有** Vue Router、Pinia、任何测试框架。Vite 代理 `/api`、`/health` → `127.0.0.1:8000`，故前端一律用相对路径。

**结论：当前前端是原型级，需要按 SPA 完整形态重建。**

---

## 2. 前端目标与范围

### 2.1 角色能力矩阵

| 能力 | 游客 | 学生 | 管理员 |
|---|---|---|---|
| 注册 / 登录 | ✅ | ✅ | ✅ |
| 浏览题库（不含答案） | ❌ | ✅ | ✅ |
| 搜索 / 筛选题目（类型/难度/标签/关键词） | ❌ | ✅ | ✅ |
| 查看已发布考试列表与详情 | ❌ | ✅ | ✅ |
| 开始考试 → 作答 → 交卷 → 看成绩 | ❌ | ✅ | ❌（后端 403） |
| 题库增删改查（可见答案与解析） | ❌ | ❌ | ✅ |
| 标签管理 | ❌ | ❌ | ✅ |
| 创建 / 编辑 / 删除 / 组卷 / 发布考试 | ❌ | ❌ | ✅ |
| 编程题代码评测 | ❌ | ⚠️ 仅留白 | ⚠️ 仅留白 |

### 2.2 明确不在本阶段范围

- Judge0 代码评测接入（后端未就绪，前端只做 UI 占位与草稿保存）
- 视频/富文本编辑器（题面按纯文本 + 简单 markdown 渲染处理）
- 通知 / 实时协作 / WebSocket
- 移动端深度适配（只做响应式基础）

---

## 3. 技术选型提案

| 关注点 | 选择 | 理由 |
|---|---|---|
| 路由 | **vue-router 4** | 必需，登录态与权限路由是核心 |
| 状态 | **Pinia** | 三块状态：auth（token+profile）、题库/考试缓存、答题会话 |
| 请求 | **Axios 实例 + 拦截器** | 已有 Axios，抽 `http.ts` 统一注入 token、错误归一化、401 拦截 |
| 类型 | **手写 TS 类型 + `api/types.ts`** | 不用代码生成，先把后端 schema 映射成 TS 联合类型 |
| UI | Element Plus（已有） | 保持一致，不引入第二套 UI 库 |
| 样式 | **SCSS + CSS 变量主题** | 少量自定义样式，Element Plus 变量覆盖 |
| 代码检查 | ESLint + Prettier + `vue-tsc` | 现有 build 已含 `vue-tsc --noEmit` |
| 测试 | Vitest（单测）+ 少量组件测试 | 后端已有接口清单可做契约测试 |
| 图表/富文本 | 暂不引入 | 避免过早复杂度 |

新增依赖：`vue-router@4`、`pinia`、`sass`、`eslint`、`prettier`、`vitest`、`@vue/test-utils`（可选）。

---

## 4. 分层架构

```
frontend/src/
├── main.ts                  # 入口：createApp → pinia → router → element-plus
├── App.vue                  # 仅 <router-view> + 全局 loading / 错误边界
├── api/                     # 【接口层】纯函数式，无 UI 依赖
│   ├── http.ts              # axios 实例：baseURL '/api'、请求拦截注入 Bearer
│   ├── errors.ts            # ApiError 归一化（401/403/404/409/422 → 友好文案）
│   ├── types.ts             # 与后端 schema 一一对应的 TS 类型
│   ├── auth.ts              # register / login / me
│   ├── questions.ts         # 题库 + 标签
│   ├── exams.ts             # 考试 + 组卷 + 发布
│   └── attempts.ts          # 作答：start / save / submit / result
├── stores/                  # 【状态层】Pinia
│   ├── auth.ts              # token、profile、角色、登录/登出/恢复会话
│   ├── questionBank.ts      # 题库分页、筛选条件、详情缓存
│   ├── exam.ts              # 考试列表/详情、组卷编辑态
│   └── attempt.ts           # 当前作答会话：题目、答案草稿、倒计时、提交状态
├── router/
│   ├── index.ts             # 路由表 + 全局守卫
│   └── guards.ts            # 认证守卫 + 角色守卫 + 标题设置
├── layouts/
│   ├── BlankLayout.vue      # 登录/注册页
│   └── MainLayout.vue       # 顶栏 + 侧边栏 + 内容区
├── views/                   # 【页面层】路由级组件
│   ├── auth/{Login,Register}.vue
│   ├── student/
│   │   ├── QuestionBank.vue     # 题库浏览（筛选 + 列表 + 分页）
│   │   ├── QuestionDetail.vue
│   │   ├── ExamList.vue
│   │   ├── ExamDetail.vue       # 考试说明 + 开始考试入口
│   │   ├── AttemptRunner.vue    # ★ 答题主界面（核心复杂页）
│   │   └── AttemptResult.vue    # 成绩单
│   └── admin/
│       ├── QuestionList.vue     # 题库管理
│       ├── QuestionEditor.vue   # ★ 题目编辑器（5 种题型动态表单）
│       ├── TagManager.vue
│       ├── ExamList.vue
│       ├── ExamEditor.vue       # 考试元信息 + 组卷
│       └── Dashboard.vue
├── components/              # 【组件层】可复用
│   ├── question/
│   │   ├── QuestionCard.vue
│   │   ├── QuestionContent.vue   # 题干 + 选项解析渲染
│   │   └── QuestionFilterBar.vue
│   ├── exam/
│   │   ├── ExamQuestionPicker.vue # 组卷选题器
│   │   └── ExamQuestionTable.vue
│   └── attempt/
│       ├── AnswerSingleChoice.vue
│       ├── AnswerMultipleChoice.vue
│       ├── AnswerTrueFalse.vue
│       ├── AnswerFillBlank.vue
│       ├── AnswerProgramming.vue   # Judge0 占位
│       ├── ExamTimer.vue
│       └── QuestionNavigator.vue   # 答题卡（跳题、已答标记）
├── composables/             # 【组合式函数】
│   ├── usePagination.ts
│   ├── useExamCountdown.ts
│   ├── useAnswerDraft.ts      # 答案本地暂存 + 防抖保存
│   └── usePermission.ts
├── utils/
│   ├── content.ts           # ★ content 解析器：拆题干与选项
│   ├── questionType.ts      # 题型枚举与标签映射
│   └── format.ts
├── styles/
│   ├── index.scss
│   ├── variables.scss       # CSS 变量主题
│   └── element-override.scss
├── types/                   # 全局类型声明
└── router.d.ts / env.d.ts
```

**依赖方向（严格单向，禁止逆向 import）**：

```
views / components  →  composables →  stores →  api →  utils
        ↓
     types
```

- `api/` 不 import 任何 Vue 组件、不 import store。
- `utils/` 纯函数，零依赖，可单测。
- `stores/` 不 import `views/`。

---

## 5. 关键模块设计

### 5.1 HTTP 层 `api/http.ts`

```ts
// 请求拦截：自动注入 token
http.interceptors.request.use((cfg) => {
  const token = authStore.token  // 或从 tokenStorage 直接读，避免循环依赖
  if (token) cfg.headers.Authorization = `Bearer ${token}`
  return cfg
})

// 响应拦截：401 → 清会话跳登录；422 → 提取 detail；统一抛 ApiError
http.interceptors.response.use(
  (r) => r.data,
  (err) => Promise.reject(normalizeError(err))
)
```

要点：
- `baseURL: '/api'`，开发环境走 Vite 代理；生产环境可改为 `import.meta.env.VITE_API_BASE_URL`。
- 401 → 调 `authStore.clear()` + `router.push('/login?redirect=...')`（拦截器里不能 import router 实例造成循环，改为在 `main.ts` 注册或用事件回调解耦）。
- 错误统一为 `ApiError { status, code, message, details }`，`message` 直接可展示给用户（后端 detail 已是英文，前端做一次中文映射表，未命中则回退原文）。

### 5.2 认证与路由守卫

```
未登录访问受保护路由 → /login?redirect=<原路径>
已登录访问 /login|/register → 重定向到 /
学生访问 /admin/* → 403 页
管理员访问学生页 → 允许（管理员同时可看题库）
```

会话恢复：应用启动时读 `sessionStorage.access_token` → 调 `GET /api/users/me` 成功则写 Pinia，失败则清空并留在登录页。**用 loading 遮罩防止期间闪现受保护内容**。

路由 meta 定义：

```ts
meta: { requiresAuth: true, roles: ['admin'], title: '题库管理' }
```

### 5.3 题库浏览（学生）

- 筛选栏：题型（单选/多选/判断/填空/编程）、难度、标签、关键词。
- 列表：卡片式，展示 `question_code`、标题、题型标签、难度、标签、分值不可见。
- 分页：`page` / `page_size`，后端上限 100。
- 详情：展示题面 + 选项 + **不含答案与解析**（后端已过滤）。

### 5.4 题目编辑器（管理员）★ 复杂度最高

按题型动态渲染表单：

| 题型 | 表单 | 答案字段 | 编程配置 |
|---|---|---|---|
| SINGLE_CHOICE | 题干 + 选项列表（可增删） | 单选下拉选择选项 key | — |
| MULTIPLE_CHOICE | 题干 + 选项列表 | 多选下拉 | — |
| TRUE_FALSE | 题干 | true/false | — |
| FILL_BLANK | 题干 + 填空数 | 字符串或数组 | — |
| PROGRAMMING | 题面 + 语言多选 + 时限/内存 + 测试用例表 | null（只读） | 必填 |

保存规则：
- **新建用 POST**（`QuestionIn`），**编辑用 PATCH**（`QuestionPatch`，局部更新）。
- 选项列表的编辑最终要回写成 `content` 文本（与 §4.3 解析器约定一致），并同步维护 `answer`。
- 测试用例表支持多行增删、切换 `is_public`（公开用例会下发到学生端，需显式提示风险）。
- 提交前做**前端校验镜像**：题型与答案格式一致性（与后端 `QuestionIn.check_question` 对齐），避免往返 422。

### 5.5 考试管理（管理员）

- 列表：状态筛选（DRAFT/PUBLISHED）、关键词、分页。
- 编辑器：标题、描述、时长（分钟）、**组卷区**。
- 组卷区：左侧题库选题器（复用题库筛选逻辑），右侧已选题表格（可拖拽排序 / 调 position、改分值、移除）。
- 分值约束：>0；position 在考试内唯一；同一题不可重复加入。
- 发布按钮：确认弹窗 → `POST /publish`；成功后状态变 `PUBLISHED`，组卷区只读。

### 5.6 答题页 `AttemptRunner.vue` ★ 核心页面

**进入流程**：
1. 从考试详情点"开始考试" → `POST /api/exams/{id}/attempts` → 得到 `attempt_id`。
2. `GET /api/exams/{id}/questions` 取题目列表（含 position / score）。
3. `GET /api/attempts/{attempt_id}` 取已保存答案 → 合并进本地草稿。

**界面布局**：
```
┌────────────────────────────────────────────┐
│ 顶栏：考试标题 | 倒计时 59:32 | 保存状态 | 交卷 │
├──────────┬─────────────────────────────────┤
│ 答题卡    │  当前题目                       │
│ 1 ●      │  第 3 题 / 共 20 题 / 5 分       │
│ 2 ●      │  [题干]                         │
│ 3 ◉      │  ○ A. xxx                       │
│ 4 ○      │  ○ B. xxx                       │
│ ...      │  [上一题][下一题]               │
└──────────┴─────────────────────────────────┘
```

**答题器组件按题型分发**（`QuestionNavigator` + 5 个 `Answer*` 组件）。

**答案保存策略**：
- 本地 `answers` Map（`exam_question_id → answer`）为唯一真相源。
- 切题 / 切页 / 关闭前 → `PUT /api/attempts/{id}/answers` 单题保存。
- 采用**防抖 + 立即保存**混合：编辑后 800ms 防抖保存，切题时立即 flush。
- 保存失败 → 本地标记「未保存」并在答题卡上红点提示，提供手动重试。
- `localStorage` 兜底草稿（key 含 attempt_id），防止意外刷新丢失。

**倒计时**：
- `useExamCountdown`：基于 `attempt.started_at + exam.duration_minutes` 计算剩余时间，秒级 tick。
- 到 0 → 自动调 `POST /submit`（后端会判为 `TIMED_OUT`）。
- 页面切后台时用 `visibilitychange` 重新校准，避免节流导致的时间漂移。
- **重要**：前端倒计时仅作 UI 提示，权威判定在后端（后端 `check_deadline` 会返回 409）。

**交卷**：
- 二次确认弹窗，展示"已答 N/总 M 题，未答题将计 0 分"。
- `POST /api/attempts/{id}/submit` → 成功后跳转 `AttemptResult`。

### 5.7 成绩单 `AttemptResult.vue`

- 顶部：总分 / 满分 / 状态 / 交卷时间。
- 表格：题号、题型、题目标题、我的答案、得分、是否正确。
- **G2 缺口**：无 `explanation` 与标准答案 → 先只显示"对/错 + 得分"，并预留展示区；若要展示解析需后端补字段。

### 5.8 content 解析器 `utils/content.ts`（G4 应对）

后端把选项内嵌在 `content` 里，例如：

```
Which keyword?
A. int
B. float
C. return
```

```ts
export interface ParsedContent {
  stem: string
  options: { key: string; text: string }[]  // [{key:'A', text:'int'}, ...]
}

export function parseQuestionContent(content: string): ParsedContent
```

规则：
- 用 `/^([A-Z])[.、)]\s*(.*)$/gm` 逐行匹配选项行。
- 匹配到的第一行之前的内容为题干；连续选项行之后的内容忽略（或作为"附加说明"保留）。
- 无匹配时，`options = []`，`stem = content`。
- 支持中英文标点 `A.` `A、` `A)` `A．`。
- 填空题允许多个 `____` 占位。

**风险说明**：该解析是前端对后端"隐式协议"的逆向依赖，后端一旦改格式即失效。建议后端在 `QuestionPublic` 中新增结构化 `options` 字段（`{key,text}[]`），前端解析器降级为**兼容回退**（有结构化字段用之，无则解析 content）。这是本次方案向后端提出的**唯一强需求**（G4 建议一并解决 G1、G2）。

---

## 6. 类型定义草案 `api/types.ts`

```ts
export type QuestionType =
  | 'SINGLE_CHOICE' | 'MULTIPLE_CHOICE' | 'TRUE_FALSE'
  | 'FILL_BLANK' | 'PROGRAMMING'

export type Difficulty = 'EASY' | 'MEDIUM' | 'HARD'
export type ExamStatus = 'DRAFT' | 'PUBLISHED'
export type AttemptStatus = 'IN_PROGRESS' | 'SUBMITTED' | 'TIMED_OUT'
export type UserRole = 'admin' | 'student'

export interface User { id: number; username: string; email: string; role: UserRole; is_active: boolean; created_at: string }
export interface Tag { id: number; name: string; category: string | null }
export interface TestCase { id: number; input_data: string; expected_output: string; is_public: boolean; score: number }
export interface Programming { id: number; allowed_languages: string[]; time_limit_ms: number; memory_limit_kb: number; test_cases: TestCase[] }
export interface QuestionPublic {
  id: number; question_code: string; type: QuestionType; title: string
  content: string; difficulty: Difficulty; created_at: string
  tags: Tag[]; programming: Programming | null
}
export interface QuestionAdmin extends QuestionPublic { answer: unknown; explanation: string | null; created_by: number }
export interface Page<T> { items: T[]; total: number; page: number; page_size: number }
export interface Exam { id: number; title: string; description: string | null; duration_minutes: number; status: ExamStatus; created_by: number; created_at: string }
export interface ExamQuestionItem { question_id: number; question_code: string; type: QuestionType; title: string; content: string; difficulty: Difficulty; position: number; score: number }
export interface Attempt { id: number; exam_id: number; status: AttemptStatus; started_at: string; submitted_at: string | null; total_score: number | null; max_score: number }
```

---

## 7. 实施路线（分阶段，每阶段可独立验收）

| 阶段 | 内容 | 产出 | 验收标准 |
|---|---|---|---|
| **F1 基建** | 依赖安装、目录骨架、`http.ts`、`types.ts`、`router` + 守卫、`auth` store、`MainLayout`/`BlankLayout`、全局样式 | 可登录、可登出、路由受保护 | 未登录访问任意页跳登录；管理员/学生分流正确 |
| **F2 题库读** | `usePagination`、`questionBank` store、题库列表/详情页、content 解析器 | 学生可浏览题库 | 筛选、分页、题型渲染正确；答案与解析不可见 |
| **F3 考试读** | `exam` store、考试列表/详情页 | 学生可查看已发布考试 | 草稿对学生 404；显示题数/总分/时长 |
| **F4 答题闭环** ★ | `attempt` store、答题页、5 个答题器、倒计时、草稿保存、交卷、成绩单 | 学生可完整完成一次考试 | 刷新不丢答案；超时自动交卷；成绩正确 |
| **F5 管理端-题库** | 题目列表、编辑器（5 题型动态表单）、标签管理 | 管理员可全量维护题库 | 前端校验镜像后端；测试用例可见性可控 |
| **F6 管理端-考试** | 考试列表/编辑器、组卷、发布 | 管理员可组卷并发布 | position 唯一性提示；发布后只读 |
| **F7 编程题占位** | 编程答题器 UI、语言选择、代码编辑区 | UI 骨架 | 明确提示"评测服务未接入" |
| **F8 打磨** | ESLint/Prettier、Vitest 单测（解析器/判分镜像/倒计时）、空态与错误态、响应式 | 质量收口 | `npm run build` 通过、`vue-tsc` 零错误 |

**F4 是整个项目的价值核心**，建议 F1–F4 优先。

---

## 8. 风险与对策

| 风险 | 等级 | 对策 |
|---|---|---|
| `content` 解析器与后端格式耦合 | 高 | 后端补结构化 `options` 字段（强烈建议）；解析器做单元测试并保留回退 |
| 考试中题目被 PUT 全量替换（G6） | 高 | 短期：后端禁止修改已被发布考试引用的题；长期：题目快照/版本化 |
| 前端倒计时与后端判定不一致 | 中 | 前端仅提示；交卷/保存遇 409 时提示"时间已到"并自动刷新结果 |
| 编程题未接入 Judge0，得分语义不清 | 中 | UI 明确标注"待评测"；`total_score` 只含客观题，UI 标注"客观题得分" |
| 多题作答频繁保存导致请求风暴 | 中 | 防抖 + 合并提交；失败重试队列 |
| token 存 `sessionStorage`，无刷新机制 | 中 | MVP 可接受；生产改 HttpOnly Cookie + 刷新令牌（后端工作） |
| 学生越权探测（改 URL 直达管理页） | 低 | 后端已强制；前端守卫只是体验层，不作为安全边界 |
| 前端表单校验与后端 422 规则漂移 | 中 | 把后端 `model_validator` 规则**逐条**移植成 TS 校验函数，加单测对齐 |

---

## 9. 待确认的决策点（需求确认清单）

请就以下各项给出结论，确认后我才动手：

**A. 技术栈**
1. 是否接受引入 `vue-router` + `Pinia`？（当前前端零路由零状态，必须引入才能做多页面）
2. 是否接受新增 `vitest` 做单测？还是先不写测试、只保证 `vue-tsc` 通过？
3. 样式方案：SCSS + Element Plus 变量覆盖，是否需要暗色主题？

**B. 业务范围**
4. 学生端是否需要"我的考试记录 / 成绩历史"？（依赖后端补 G3 接口）
5. 管理员是否需要查看学生的作答详情/成绩统计？（当前后端无此接口，需扩展）
6. 编程题在本阶段是"仅占位 UI"还是"等待 Judge0 一起做"？

**C. 后端缺口处理**
7. G1（考试题目接口缺编程题配置）——是否同意在后端补字段？我可以一并出后端改动方案。
8. G2（成绩单缺解析与标准答案）——是否要展示解析？
9. G4（选项无结构化字段）——是否同意后端在题目响应中新增 `options: {key,text}[]`，前端解析器降级为回退？
10. G3/G5 之外，是否还有前端急需但后端缺失的接口？

**D. 交互细节**
11. 答题页布局：左侧答题卡 + 右侧单题（推荐），还是一题一页全屏？
12. 答案保存时机：切题立即保存 + 防抖自动保存（推荐），还是只在交卷时统一提交？
13. 是否需要"考试未开始前先看题"的练习模式？（后端需新增）
14. 语言：界面文案全中文（当前后端 detail 为英文，前端做中文映射），确认？

**E. 备份**
15. 副本是否需要放到 `/` 根目录（需 root）？还是接受 `/home/china/test-website-backup-20261107`？

---

## 10. 附：与后端 schema 的字段级对照（前端易错点清单）

1. `POST /api/exams` / `PATCH /api/exams/{id}`：查询参数名是 `status`（`alias="status"`），不是 `status_filter`。
2. `GET /api/questions` 列表响应 `items` 元素类型在 admin 与 student 下**字段不同**（admin 多 `answer`/`explanation`/`created_by`），前端 TS 用联合类型处理。
3. `PUT /api/attempts/{id}/answers` 请求体是 `{ exam_question_id, answer }`，**一次只提交一题**，不是批量数组。
4. `PUT /api/questions/{id}` 是全量替换且会重建测试用例 ID；编辑界面默认走 `PATCH`。
5. `POST /api/questions` 的 `answer` 对编程题必须为 `null`；非编程题带 `programming` 会被 422 拒绝。
6. `GET /api/attempts/{id}` 返回 `{ attempt, answers[] }`；`answers` 里只有已保存过的题。
7. `GET /api/attempts/{id}/result` 在 `IN_PROGRESS` 状态返回 409。
8. 删除题目时若被考试引用返回 409（前端需把该错误映射为友好提示，而非通用报错）。
9. 所有分页响应统一 `{ items, total, page, page_size }`。
10. `GET /api/exams` 中 `total` 由 `len(db.scalars(stmt).all())` 计算，**全量取行**——数据量大时是后端性能隐患（前端分页正常，但建议后端改 `count()`）。

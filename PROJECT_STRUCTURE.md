# Test WebSite — 项目结构与现状摘要

> 在线考试与题库管理系统。本文概括**栈、核心表、阶段状态**，便于快速摸清仓库，不替代功能总览。  
> **文档索引：** [`docs/README.md`](docs/README.md)  
> **全功能与管理结构主文档（功能变更须同步）：** [`docs/系统功能与管理结构总览.md`](docs/系统功能与管理结构总览.md)  
> **部署：** [`DEPLOYMENT.md`](DEPLOYMENT.md) · **本地启动：** [`README.md`](README.md) · **API 清单：** [`api_inventory.txt`](api_inventory.txt)

**文档修订：** 2026-12-02  
**Alembic head：** `20261202_0051`

---

## 架构（中文）

| 层 | 技术 | 说明 |
|---|---|---|
| 前端 | Vue 3、TypeScript、Vite、Element Plus、Pinia、Axios | 管理端 / 学生端同仓；路由按角色守卫 |
| 后端 | FastAPI、Pydantic 2、SQLAlchemy 2 | 业务前缀 `/api`；OpenAPI 于 `/api/docs` |
| 数据库 | PostgreSQL 16 + Alembic | **禁止**用 `create_all` 当生产建表手段 |
| 评测 | Judge0 CE（可选） | `JUDGE0_*`（含并发/用户限流）；默认关闭，失败可降级待阅卷 |
| 缓存/队列预留 | Redis 7 | compose 已起；主路径暂不强依赖 |
| 访问控制 | JWT + 角色 + 组织隔离 | 练习数据按学生本人隔离；归档后限制学生看卷 |

其他要点：

- **题干图片：** `question_assets.data` 存二进制；内容引用 `asset://{storage_key}`；Excel 导入可从表格内嵌图提取。
- **管理员：** `departments` + `admins`；主管部门审核注册、管平级账号/部门；登录仍走 `users`。
- **学生：** `students` 档案（手机号登录；身份证对接花名册与业务身份；自助注册须花名册且待审）；`roster_students` 本地镜像（按身份证唯一）；改班经 `class_change_requests` 审核后同步班级成员。
- **反馈 / 消息：** `feedback_tickets` + `chat_*`；学生与普通管理员可提反馈；同组织私信。

---

## 目录速查

```text
test-website/
├── backend/                 # FastAPI 应用、Alembic、脚本与测试
├── frontend/                # Vue 管理端/学生端
├── deploy/judge0/           # 可选编程题评测栈
├── docs/                    # 设计 / 实施 / 报告（见 docs/README.md）
├── docker-compose.yml       # 本地 db + redis
├── docker-compose.prod.yml  # 生产 db/redis/api/web
├── api_inventory.txt        # API 人读清单（按业务域）
├── DEPLOYMENT.md
├── PROJECT_STRUCTURE.md     # 本文件
└── README.md
```

---

## 核心表（摘要）

`users`、`departments`、`admins`、`students`、`class_change_requests`、  
`roster_import_batches`、`roster_students`、  
`feedback_tickets`、`chat_conversations`、`chat_participants`、`chat_messages`、  
`organizations`、`classes`、`class_members`、  
`questions`（含 `SHORT_ANSWER` / `qa_rubrics` / `content_hash` / `deleted_at`）、  
`question_import_batches`、`question_import_reviews`、`question_assets`、  
`tags`、`question_tags`、`learning_stages`、`question_stages`、  
`exam_categories`、`question_categories`、编程题配置与用例、  
`exams`（归档字段、`scores_published`、`focus_leave_limit`、`deleted_at`）、`exam_*`、  
`exam_attempts`、`attempt_answers`（阅卷 / `judge_detail`）、  
`exam_behavior_events`、`exam_broadcasts`、  
`homeworks`、`homework_questions`、`homework_assignees`、`homework_submissions`、  
`practice_sessions`、`practice_answers`、练习题单/收藏/笔记/每日一题相关表、  
`score_export_jobs`

**回收站：** `DELETE /api/questions/{id}`、`DELETE /api/exams/{id}` 为软删除；管理员在 `/admin/recycle-bin` 恢复或彻底删除（`/api/admin/recycle-bin/*`）。有作答记录的考试彻底删除受主管部门权限约束。

分域说明与 ER：[`docs/数据库结构说明.md`](docs/数据库结构说明.md) · [`docs/assets/database-erd-overview.png`](docs/assets/database-erd-overview.png)

---

## 分阶段状态

| 阶段 | 状态 | 文档 |
|---|---|---|
| P0 标签 / 导入基础 | 已落地 | `docs/implement/phases/P0_实施记录.md` |
| P1 组卷 / 快照 | 已落地 | `docs/implement/phases/P1_实施记录.md` |
| P2 排期 / 入口 / 共享 | 已落地 | `docs/implement/phases/P2_实施记录.md` |
| P3 刷题 / 错题 / 题单等 | 已落地 | `docs/implement/phases/P3_实施记录.md` |
| P4 问答 / 图片 / 导出 / 归档 | 已落地 | `docs/implement/phases/P4_实施记录.md` |

近期增强（节选）：Excel **按题型分表**导入模板、题干列**内嵌图片提取**、导入批次与重复审核、练习 P3.1/P3.2、普通管理员侧栏按权限隐藏入口等。详见功能总览修订表与 `docs/implement/features/`。

---

## 仍存缺口（对照验收）

对照总册：[`docs/implement/第一次优化实施结果.md`](docs/implement/第一次优化实施结果.md)。

- 方案级「超大文件异步导入 worker」仍弱；预览确认、ZIP、分表、批次、内嵌图已落地（见 Excel / 批量导入实施记录）。
- 完整富文本编辑器；Judge0 生产级多 worker 与「仅跑公开用例」调试接口仍可加强。
- 异步导出 worker、独立操作审计日志表尚未产品化。

---

## 验收约束

每个阶段应核对：迁移可升级、后端可启动、前端 typecheck/lint/test/build、关键 API 与主流程。  
**未实测项不得记为通过。** 禁止对用户真实库运行会清库/毁数据的脚本。

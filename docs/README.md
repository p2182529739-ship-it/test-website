# 文档目录

本目录按用途分层。**日常开发以「系统功能总览」为现行真相**；根目录 README / 部署 / 结构文档负责启动与工程摘要；设计方案与实施记录按需查阅。

## 先看这些（现行）

| 文档 | 作用 |
|---|---|
| [系统功能与管理结构总览.md](./系统功能与管理结构总览.md) | **产品主文档**：功能、角色权限、菜单、API 域、主流程；功能变更必须同步 |
| [数据库结构说明.md](./数据库结构说明.md) | 表分域与 ER 概览 |
| [assets/](./assets/) | 配图（如 ER） |
| 根目录 [README.md](../README.md) | 本地开发启动（中文） |
| 根目录 [PROJECT_STRUCTURE.md](../PROJECT_STRUCTURE.md) | 工程栈、核心表、阶段状态摘要 |
| 根目录 [DEPLOYMENT.md](../DEPLOYMENT.md) | 生产 Docker 部署与运维（中文） |
| 根目录 [api_inventory.txt](../api_inventory.txt) | API 人读清单（按业务域；字段级以 `/api/docs` 为准） |

## 目录结构

```text
docs/
├── README.md                          ← 本索引
├── 系统功能与管理结构总览.md           ← 现行主文档
├── 数据库结构说明.md
├── assets/
├── design/                            ← 设计方案（相对稳定，对照用）
│   ├── 第一次优化设计方案.md          ← 需求与验收原文
│   ├── 编程题自动评测设计方案.md
│   ├── BACKEND_REMEDIATION_PLAN.md
│   ├── FRONTEND_ARCH_PROPOSAL_v2.md
│   └── archive/                       ← 已取代的旧提案
├── implement/                         ← 实施与验收记录
│   ├── 第一次优化实施结果.md          ← 验收总册（对照设计方案）
│   ├── phases/                        ← P0～P4 分阶段记录
│   └── features/                      ← 单功能实施记录
└── reports/                           ← 测试 / 专项优化报告（归档）
```

## 按主题找文档

### 设计与验收

- 总体方案：[design/第一次优化设计方案.md](./design/第一次优化设计方案.md)
- 验收对照：[implement/第一次优化实施结果.md](./implement/第一次优化实施结果.md)
- 阶段记录：[implement/phases/](./implement/phases/)（P0 标签导入 → P4 问答导出归档）

### 导入 / 题库

- Excel 预览确认（含按题型分表、内嵌图片提取）：[implement/features/Excel导入预览确认实施记录.md](./implement/features/Excel导入预览确认实施记录.md)
- 批量导入增强（模板 / 文档识别 / 重复审核）：[implement/features/批量导入增强实施记录.md](./implement/features/批量导入增强实施记录.md)
- Word 导入：[implement/features/Word试卷导入实施记录.md](./implement/features/Word试卷导入实施记录.md)
- 学习阶段 / 考试分类：[学习阶段](./implement/features/学习阶段实施记录.md) · [考试分类](./implement/features/考试分类实施记录.md)

### 考试与运维

- 生命周期（运行态 / 成绩公布）：[implement/features/考试生命周期增强实施记录.md](./implement/features/考试生命周期增强实施记录.md)
- 回收站：[implement/features/回收站软删除实施记录.md](./implement/features/回收站软删除实施记录.md)
- 时间窗口问题：[reports/2026-11-24考试时间窗口业务优化报告.md](./reports/2026-11-24考试时间窗口业务优化报告.md)

### 账号 / 反馈 / 消息

- 管理员注册与部门：[implement/features/管理员注册实施记录.md](./implement/features/管理员注册实施记录.md)
- 学生注册与改班：[implement/features/学生注册与改班实施记录.md](./implement/features/学生注册与改班实施记录.md)
- 反馈与聊天：[implement/features/问题反馈实施记录.md](./implement/features/问题反馈实施记录.md)

### 刷题 / 编程评测

- 刷题完善（对标牛客/力扣）：[design/刷题功能完善设计方案.md](./design/刷题功能完善设计方案.md)
- 编程评测设计：[design/编程题自动评测设计方案.md](./design/编程题自动评测设计方案.md)
- 编程评测实施结果：[implement/features/编程题自动评测实施结果.md](./implement/features/编程题自动评测实施结果.md)
- P3 实施记录：[implement/phases/P3_实施记录.md](./implement/phases/P3_实施记录.md)

### 工程提案（历史）

- 前端架构 v2：[design/FRONTEND_ARCH_PROPOSAL_v2.md](./design/FRONTEND_ARCH_PROPOSAL_v2.md)
- 后端修复方案：[design/BACKEND_REMEDIATION_PLAN.md](./design/BACKEND_REMEDIATION_PLAN.md)
- 前端 v1（已取代）：[design/archive/FRONTEND_ARCH_PROPOSAL_v1.md](./design/archive/FRONTEND_ARCH_PROPOSAL_v1.md)

## 维护约定

1. **功能 / 权限 / 菜单 / 核心表变更** → 更新 `系统功能与管理结构总览.md`（含修订记录一行），并视情况改 `数据库结构说明.md`、`PROJECT_STRUCTURE.md`。
2. **新开功能** → 可在 `implement/features/` 增加短实施记录；不要只写实施记录而漏改总览。
3. **API 增删** → 同步根目录 `api_inventory.txt`（或从 OpenAPI 重新导出）；字段级仍以 `/api/docs` 为准。
4. **测试报告 / 一次性排查** → 放 `reports/`，文件名带日期。
5. **已被取代的方案** → 放 `design/archive/`，勿继续当现行规范引用。

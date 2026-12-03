# Test WebSite

Vue 3 + FastAPI + PostgreSQL **在线考试与题库管理系统**（组织内多角色：主管部门 / 普通管理员 / 学生）。

**文档入口：** [`docs/README.md`](docs/README.md)  
**功能与权限主文档（变更须同步）：** [`docs/系统功能与管理结构总览.md`](docs/系统功能与管理结构总览.md)  
**生产部署：** [`DEPLOYMENT.md`](DEPLOYMENT.md)  
**工程结构摘要：** [`PROJECT_STRUCTURE.md`](PROJECT_STRUCTURE.md)  
**API 人读清单：** [`api_inventory.txt`](api_inventory.txt)（字段级以 `/api/docs` 为准）

> 本 README 侧重**本地开发启动**。系统能力已覆盖题库、Excel/Word 导入、组卷发布、刷题、阅卷导出、反馈与私信等，请勿仅按下方「认证」接口理解产品范围。

---

## 环境要求

- Python 3.11+
- Node.js 20+
- Docker + Docker Compose（本地用于 PostgreSQL / Redis；可选 Judge0）

---

## 本地启动

### 1. 环境变量与基础服务

```bash
cp .env.example .env
# 编辑 .env：将 SECRET_KEY 换成足够长的随机串
# 生成示例：python3 -c "import secrets; print(secrets.token_urlsafe(48))"

docker compose up -d db redis
```

说明：`docker-compose.yml` 只起数据库与 Redis；API 与前端一般在本机进程运行，便于热重载。

### 2. 后端

```bash
cd backend
python -m venv .venv
source .venv/bin/activate   # Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head        # 应用数据库迁移（不要用 create_all 当生产方案）
uvicorn app.main:app --reload --port 8000
```

- API 文档：http://localhost:8000/api/docs  
- 健康检查：http://localhost:8000/health  

### 3. 前端（另开终端）

```bash
cd frontend
npm install
npm run dev
```

浏览器打开 http://localhost:5173 。开发态前端通过 Vite 代理访问后端 `/api`。

### 4. 创建管理员（可选）

在已激活的 backend 虚拟环境中：

```bash
python scripts/create_admin.py
```

---

## 常用能力速览（非完整）

| 域 | 说明 |
|---|---|
| 题库 | 六种题型、标签、学习阶段、考试分类；软删除进回收站 |
| 导入 | Excel **按题型分表**模板（题干图片列可插入图片）；Word/文档预览确认；重复题审核 |
| 考试 | 草稿组卷 / 模板一键组卷、发布、考试码与班级链接、成绩公布、归档 |
| 刷题 | 题库练习、会话、错题、收藏笔记、题单、每日一题 |
| 编程题 | 可选 Judge0 自动评测（见 `deploy/judge0/`） |
| 协作 | 反馈工单、组织内私信 |

更细流程与菜单见功能总览文档。

---

## 题目 Excel 导入（本地联调提示）

1. 管理端题库页下载模板：`GET /api/questions/import/template`  
2. 按「单选 / 多选 / 判断 / 填空 / 编程 / 问答」分表填写；需要配图时在「题干图片」列 **插入→图片**  
3. 上传 `.xlsx` → `POST /api/questions/import/excel/preview` 预览确认后再入库  

详解：[`docs/implement/features/批量导入增强实施记录.md`](docs/implement/features/批量导入增强实施记录.md)

---

## 编程题编辑器（离线 Monaco）

编程答题编辑器使用本机静态资源 `frontend/public/monaco/vs`（由 `npm install` / `predev` / `prebuild` 从 `monaco-editor` 复制），**不依赖** `cdn.jsdelivr.net`。学生机只需能访问考试站点（机房内网即可），无需公网。

若目录缺失可手动执行：`cd frontend && npm run copy:monaco`。

## 编程题 Judge0（可选）

```bash
cd deploy/judge0
sudo docker compose up -d
# 根目录 .env：JUDGE0_ENABLED=true  JUDGE0_URL=http://localhost:2358
# 然后重启 API
```

---

## 注意事项

- **库结构以 Alembic 为准**；禁止在用户库上跑会清库的测试脚本（如误用带破坏性的全量 API 测试）。
- `docker-compose.yml` 中的数据库口令与端口仅适合本机开发，**不要**直接用于公网。
- 访问令牌目前存在前端 `sessionStorage`；公网部署请参考 `DEPLOYMENT.md` 上线检查清单（HTTPS、限流、密钥等）。
- Redis 已随 compose 启动，可供后续异步任务等扩展；主业务路径当前以 PostgreSQL + API 为准。

---

## 生产部署

见 [`DEPLOYMENT.md`](DEPLOYMENT.md)：`docker-compose.prod.yml`、环境模板、备份与 Judge0、上线检查清单。

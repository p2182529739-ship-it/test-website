# 部署说明 — Test WebSite

面向生产环境的 Vue 3 + FastAPI + PostgreSQL 打包与运维说明。  
本地开发请优先看根目录 [`README.md`](README.md)；产品能力以 [`docs/系统功能与管理结构总览.md`](docs/系统功能与管理结构总览.md) 为准。

**更新日期：** 2026-11-25

---

## 交付物一览

| 文件 / 目录 | 作用（中文） |
|---|---|
| `backend/Dockerfile` | 多阶段 Python 3.11 镜像：先编依赖轮子，再瘦身运行；非 root 用户 |
| `frontend/Dockerfile` | 多阶段 Node 20 构建前端 → Nginx 1.27 运行静态资源 |
| `frontend/nginx.conf` | 托管 SPA，并把 `/api` 反代到后端容器 |
| `docker-compose.prod.yml` | 生产四服务：`db`、`redis`、`api`、`web`（Judge0 可外挂） |
| `docker-compose.yml` | 本地只起 `db` / `redis`（API、前端一般本机跑） |
| `deploy/judge0/` | 本地/侧车 Judge0 CE（编程题自动评测，与主库隔离） |
| `.env.example.production` | 生产环境变量模板（复制为 `.env` 后改密） |
| `.env.example` | 本地开发环境变量模板 |

**端口原则：** 只有 `web`（Nginx）对外暴露主机端口；Postgres、Redis 留在 Docker 内网。

---

## 架构

```
                    ┌─────────────────────────────┐
   浏览器 ─────────▶│ web (nginx:80)              │
                    │  ├─ /            → SPA 页面 │
                    │  ├─ /assets/     → 带 hash 静态资源 │
                    │  └─ /api/        → api:8000 │
                    └──────────────┬──────────────┘
                                   │ Docker 内网
                    ┌──────────────▼──────────────┐
                    │ api (uvicorn:8000)          │
                    │  启动前：alembic upgrade head │
                    └──────┬───────────────┬──────┘
                           │               │
                  ┌────────▼──────┐ ┌──────▼────────┐
                  │ db (PostgreSQL 16) │ │ redis 7     │
                  └───────────────┘ └───────────────┘
                           │
              （可选）Judge0 CE：编程题自动评测
```

前端与 API 同域（都经 Nginx），常见请求无需 CORS 预检，也**不必**设置 `VITE_API_BASE_URL`（留空即可，走相对路径 `/api`）。

---

## 生产部署步骤

### 1. 准备环境变量

```bash
cd /path/to/test-website
cp .env.example.production .env
```

生成密钥并写入 `.env`：

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"   # → SECRET_KEY
python3 -c "import secrets; print(secrets.token_urlsafe(24))"   # → POSTGRES_PASSWORD
```

将 `CORS_ORIGINS` 设为对外访问源，例如 `https://exam.example.com`。

> **注意**
> - `SECRET_KEY` 用于签发 JWT；更换后所有已登录会话失效。
> - 若是在**已有数据卷**上升级，`POSTGRES_PASSWORD` 必须与当初初始化库时一致，否则连不上库。

### 2. 构建并启动

```bash
docker compose -f docker-compose.prod.yml up -d --build
```

`api` 容器启动命令会先执行 `alembic upgrade head`，再拉起 Uvicorn，**部署时自动迁移库结构**。

### 3. 验证

```bash
docker compose -f docker-compose.prod.yml ps          # 各服务应为 healthy
curl http://localhost/health                          # {"status":"ok"}  — 容器探针
curl http://localhost/api/health                      # {"status":"ok"}  — 经 Nginx 的 API 健康检查
curl -s http://localhost/api/docs | head              # 应能打开 Swagger（生产可按需关闭）
```

### 4. 创建首个管理员

```bash
docker compose -f docker-compose.prod.yml exec api python scripts/create_admin.py
```

按脚本提示设置用户名与密码。后续普通管理员也可走「管理员注册 + 主管部门审核」流程。

---

## 更新已有部署

```bash
git pull
docker compose -f docker-compose.prod.yml up -d --build
```

`index.html` 响应为 `no-cache`，`/assets/` 下带 hash 的资源可长期缓存，用户刷新即可拿到新前端，无需清 CDN（若未另配 CDN）。

---

## 编程题编辑器（离线）

前端通过同源路径 `/monaco/vs` 加载 Monaco（构建前 `copy-monaco` 从 `node_modules` 拷到 `public/monaco`），机房无公网时编辑器仍可打开。生产 Nginx 已为 `/monaco/` 单独配置，避免落入 SPA 回退。

## 编程题自动评测（Judge0）

本地/侧车 Judge0 CE 在 `deploy/judge0/`（自带独立 postgres/redis，与主业务库隔离）。

```bash
cd deploy/judge0
sudo docker compose up -d db redis && sleep 10 && sudo docker compose up -d
curl -s http://127.0.0.1:2358/about
```

在项目根目录 `.env`（或生产 compose 环境）中设置：

```bash
JUDGE0_ENABLED=true
JUDGE0_URL=http://localhost:2358
# 若 Judge0 与 api 在同一 Docker 网络，可用：http://judge0:2358
# 应用侧限流（与 Judge0 workers 副本配合）
JUDGE0_MAX_CONCURRENT=4
JUDGE0_USER_RATE_PER_MINUTE=20
```

然后重启 API。镜像体积约 14GB，建议磁盘空闲 ≥15GB；部分 Ubuntu 需内核参数 `systemd.unified_cgroup_hierarchy=0`。

并发考试/作业评测时，提高 `deploy/judge0` 中 `workers` 副本（见该目录 README 的 `deploy.replicas`），并同步调大 `JUDGE0_MAX_CONCURRENT`，避免应用侧信号量与沙箱吞吐不匹配。

更完整说明：

- [`docs/implement/features/编程题自动评测实施结果.md`](docs/implement/features/编程题自动评测实施结果.md)
- [`deploy/judge0/README.md`](deploy/judge0/README.md)

未启用时，编程题可仍入库，判分会降级为「待阅卷 / 不可用」，不影响客观题考试。

---

## 日常运维

**看日志**

```bash
docker compose -f docker-compose.prod.yml logs -f api
docker compose -f docker-compose.prod.yml logs -f web
```

**备份数据库**

```bash
docker compose -f docker-compose.prod.yml exec -T db \
  pg_dump -U testsite -Fc testsite > backup-$(date +%F).dump
```

（`-Fc` 为自定义格式，配合 `pg_restore`；纯 SQL 可用默认文本格式。）

**恢复**

```bash
# 自定义格式示例
docker compose -f docker-compose.prod.yml exec -T db \
  pg_restore -U testsite -d testsite --clean --if-exists < backup-YYYY-MM-DD.dump
```

**扩容建议**

当前 `api` 为单进程 Uvicorn（`--workers 1`）。需要更高并发时，优先水平复制多个 `api` 副本并在前置负载均衡分流；会话状态在 JWT + 数据库，API 本身无状态。

**接口清单**

人读版接口域说明见根目录 [`api_inventory.txt`](api_inventory.txt)；字段级 schema 以运行中的 `/api/docs` 为准。

---

## 上线前检查清单

应用代码按仓库现状部署即可；下列项需在基础设施侧自行落实：

- [ ] **HTTPS** — 在 `web` 容器前用宿主机反代或负载均衡终止 TLS，并强制 HTTP→HTTPS。
- [ ] **真实密钥** — `SECRET_KEY`、`POSTGRES_PASSWORD` 已换成随机值（非模板占位符）。
- [ ] **`CORS_ORIGINS`** — 设为真实对外 Origin。
- [ ] **限流** — API 本身无限流；至少在边缘对 `/api/auth/login`、`/api/auth/register` 做限速。
- [ ] **Token 存放** — 当前前端使用 `sessionStorage` 存访问令牌；对外公网建议改为 HttpOnly Cookie + CSRF，或缩短 `ACCESS_TOKEN_EXPIRE_MINUTES`。
- [ ] **找回密码** — 产品尚未提供自助重置密码流程。
- [ ] **操作审计** — 尚无独立管理员操作审计表。
- [ ] **日志汇聚** — 容器只打 stdout/stderr，需自行接入采集。
- [ ] **监控告警** — `/health` 已作健康检查；建议对重启次数与 5xx 告警。
- [ ] **定时备份** — Postgres 数据卷不会自动备份，请配 cron / 云快照。
- [ ] **Judge0（若启用）** — 磁盘、cgroup、网络安全与 `JUDGE0_*` 已核对。

---

## 不使用 Docker 时（本机 / 开发近似）

**后端**

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
# 先按 README 用 docker compose 起好本地 db/redis，或自备 PostgreSQL
export SECRET_KEY="<生成值>"
export DATABASE_URL="postgresql+psycopg://testsite:testsite@localhost:5432/testsite"
alembic upgrade head
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload --proxy-headers
```

**前端**

```bash
cd frontend
npm ci
npm run build          # 产物在 dist/
# 开发：npm run dev → http://localhost:5173
```

生产静态托管时：任意能把未知路径回退到 `index.html` 的静态服务器均可，并把 `/api` 反代到后端。可直接参考已打包的 `frontend/nginx.conf`。

---

## 相关文档

| 文档 | 内容 |
|---|---|
| [`README.md`](README.md) | 本地快速启动 |
| [`PROJECT_STRUCTURE.md`](PROJECT_STRUCTURE.md) | 工程栈与核心表摘要 |
| [`docs/README.md`](docs/README.md) | 文档索引 |
| [`docs/系统功能与管理结构总览.md`](docs/系统功能与管理结构总览.md) | 功能 / 权限 / 流程主文档 |
| [`api_inventory.txt`](api_inventory.txt) | API 人读清单（按业务域） |

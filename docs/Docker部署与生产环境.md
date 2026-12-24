# Docker 部署与生产环境指南（F 批）

> 对应开发任务：优化 Docker 部署与生产环境配置（P1）。
> 相关文件：`backend/Dockerfile`、`docker-compose.yml`、`docker-compose.prod.yml`、
> `.dockerignore`、`backend/scripts/preflight.py`、`backend/app/core/config.py`。

## 1. 拓扑：单容器 Web + Neo4j（+ 可选 MySQL）

```
浏览器 ──:8000────▶ web 容器（uvicorn：FastAPI + 前端 dist 同源托管）
                         │
                         ├── SQLite 文件（卷 kgqa-data:/app/data）或 MySQL（profile: mysql）
                         ├── Neo4j（bolt://neo4j:7687，卷 kgqa-neo4j）
                         └── 备份 / 日志（卷 kgqa-backup、kgqa-logs）
```

- **为什么单容器**：项目已有 `FRONTEND_DIST` 单端口托管能力（`start.py --public` 同一套）。
  前端由后端同源提供，**不需要 nginx 与 CORS**，只暴露 8000 一个端口；容器内非 root（uid 10001）运行。
- **默认 SQLite**：零外部依赖即可起；要 MySQL 时启用 `profiles: ["mysql"]` 并在 `.env` 设
  `DB_BACKEND=mysql` 与 `MYSQL_*`（`MYSQL_HOST=mysql`）。
- **前端构建**在 Docker 多阶段构建里完成（node:22-alpine → python:3.12-slim），镜像自带 `frontend_dist`。

## 2. 快速开始

```bash
# 1) 准备环境变量（仓库根目录执行）
cp backend/.env.example backend/.env
#    至少填写：SECRET_KEY（>=32 位随机串）、NEO4J_PASSWORD、LLM_API_KEY、EMBEDDING_API_KEY

# 2) 启动（首次会构建镜像，需可访问 npm / pip 源）
docker compose up -d --build

# 3) 验证
curl http://localhost:8000/health                  # {"status":"ok"}
curl http://localhost:8000/health/deps             # 依赖 + 耗时 + schema 版本 + 磁盘
docker compose ps                                  # web / neo4j 均 healthy
# 浏览器：http://localhost:8000（引导账号口令见后端启动日志）

# 4) 查看日志 / 停止
docker compose logs -f web
docker compose down                                # 数据卷保留；加 -v 才会删除卷
```

> `docker-compose.yml` 中 `NEO4J_AUTH` 默认 `neo4j/changeme` 仅用于本地试跑，**部署前必须改** `NEO4J_PASSWORD`。

## 3. 生产环境

```bash
# 生产覆盖：APP_ENV=production、关闭 /docs、JSON 日志、强制 SECRET_KEY/NEO4J_PASSWORD/CORS 显式配置、
# Neo4j 不对宿主机暴露端口
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

生产硬性约束（由 `core/config.py` 启动时强制，不满足直接拒绝启动）：

| 约束 | 行为 |
|---|---|
| `APP_ENV=production` 时 `SECRET_KEY` 必须来自环境变量（长度 ≥32） | 否则启动即失败 |
| `APP_ENV=production` 时 `CORS_ORIGINS` 不得包含 `*` | 否则启动即失败 |

部署前体检（只读，不改配置）：

```bash
cd backend && python scripts/preflight.py
```

检查项：密钥来源与长度、CORS 通配符、Neo4j/LLM/Embedding 配置、关系库后端、SQLite/上传/备份/日志目录可写性、
定时备份与启动前备份开关、`mysqldump`/`mysql` 客户端是否存在（MySQL 模式）、接口文档开关。存在 `FAIL` 时退出码为 1。

推荐的生产设置：

| 变量 | 建议 | 说明 |
|---|---|---|
| `APP_ENV` | `production` | 启用上述强校验 |
| `DOCS_ENABLED` | `0` | 关闭 `/docs`、`/openapi.json` |
| `LOG_JSON` | `1` | 单行 JSON 日志，便于采集 |
| `LOG_TO_FILE` | `1`（镜像默认） | 日志卷 `kgqa-logs`，按 10MB × 5 份轮转 |
| `BACKUP_SCHEDULE_ENABLED` | `1` | 每 24h 定时备份到 `kgqa-backup`（`BACKUP_INTERVAL_HOURS` 可调） |
| `AUTO_BACKUP_KEEP` | 默认 `10` | 每类备份保留份数（启动前 / 手动 / 定时各自轮转） |
| `CORS_ORIGINS` | 实际访问域名 | 单端口同源部署时填访问地址即可，禁止 `*` |

## 4. 备份与恢复（容器内）

```bash
# 管理端「系统监控」页可查看备份列表并点「立即备份」（写审计日志）；
# 也可以直接用脚本：
docker compose exec web python scripts/restore_db.py --list
docker compose exec web python scripts/restore_db.py --from /app/backup/manual/app.db.xxxx.bak --dry-run
# 确认后在维护窗口执行（会先把当前库快照到 /app/backup/pre_restore/）：
docker compose exec web python scripts/restore_db.py --from /app/backup/manual/app.db.xxxx.bak --confirm
# 恢复后重启 web，核对 /health/deps 与关键页面
docker compose restart web
```

MySQL 模式：`mysqldump`/`mysql` 客户端随容器基础镜像**不保证存在**；生产建议用云数据库快照或宿主机定时
`mysqldump`，`backup.create_backup` 找不到工具时会明确报错而不会静默跳过。

## 5. 多 worker 与指标 / 备份的注意点

- 本项目的请求指标（`core/metrics.py`）、异常/慢请求环形缓冲、定时备份调度都在**进程内**。
  容器默认单 worker（`uvicorn app.main:app`）；如需多 worker：
  - 请求指标按进程各记一份（不聚合）；
  - 定时备份只在一个进程开启（其余实例设 `BACKUP_SCHEDULE_ENABLED=0`），或关闭进程内调度改用外部 cron；
  - MySQL 迁移可安全并发（`GET_LOCK` 串行化）；SQLite 建议首次单进程完成迁移后再扩。
- `--workers N` 启动时请把 `LOG_TO_FILE` 保持开启并由日志卷收集，避免多进程控制台日志混杂难查。

## 6. 升级与排障

- **升级**：`git pull && docker compose up -d --build`。启动时 Alembic 自动 `upgrade head`（先自动备份再迁移）。
- **健康检查**：`/health` 只表示进程存活（不查库，登录页 3 秒超时内必有响应）；
  `/health/deps` 返回关系库/Neo4j 连通状态与耗时、数据库后端与 schema 版本、上传/备份目录剩余空间，
  依赖异常时返回 `status=degraded` 而不是 500。
- **常见问题**：
  - `web` 一直 unhealthy：`docker compose logs web` 看启动自检警告（缺 `NEO4J_PASSWORD` / `LLM_API_KEY` 不会阻塞启动，但图谱/抽取会降级）；
  - Neo4j 连不上：确认 `NEO4J_PASSWORD` 与 `NEO4J_AUTH` 一致；`docker compose ps` 看 neo4j healthcheck；
  - 上传/备份目录权限：容器以 uid 10001 运行，命名卷由 Docker 初始化；若改用宿主机目录挂载，请 `chown 10001`；
  - 登录后 token 全失效：更换了 `SECRET_KEY`；生产必须固定环境变量，不要用本地随机密钥文件。

## 7. CI 中的 Docker 检查

`.github/workflows/ci.yml` 的 `docker` job 只做两件事（不推送镜像）：
`docker compose -f docker-compose.yml config -q` 校验编排语法；
`docker build -f backend/Dockerfile -t kgqa-ci:latest .` 验证多阶段构建可完成。

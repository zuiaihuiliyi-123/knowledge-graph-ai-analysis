# AGENTS.md

This file provides guidance to Codex (claude.ai/code) when working with code in this repository.

## 项目背景

"服务外包大赛"（A10 赛题）参赛项目：基于 AIGC 的课程知识图谱智能构建与学习系统。核心链路：课程文档（PDF/TXT/DOCX/MD）→ LLM 抽取知识点与关系 → Neo4j 知识图谱 → 图谱可视化 + RAG 问答 + 学习路径推荐。8 周赛程，交付物除代码外还包括 Prompt 工程记录、知识抽取测试报告、问答测试集（20+ 题）、演示视频与 PPT。

- 开发计划在仓库内有三个版本，按时间递进：[docs/项目说明_初稿.md](docs/项目说明_初稿.md)（最初的阶段清单）→ [docs/项目说明_v1.md](docs/项目说明_v1.md)（第一版计划书）→ [docs/项目说明_v2.md](docs/项目说明_v2.md)（V2.0，含赛题核心指标对照，**以它为准**）。注意 v2 的部分技术描述（如"Chroma 向量库"）已被代码取代，实现细节以代码为准
- `docs/` 下有 29 份专题文档（数据库设计、题库功能、协作与图谱共享、知识点自动标注设计、论文算法复现实验、评测运行简明教程、问题修复记录、交付说明…），完整分类索引见 [docs/README.md](docs/README.md)。**改对应模块前先查**——多数设计决策与实测数据都记在里面
- 根 [README.md](README.md) 是唯一总入口（定位 / 功能 / 快速开始 / 环境变量 / 验证与评测 / 文档索引），本文件只补充"改代码必读"的架构约束与历史坑，两者分工不重复。答辩材料（PPT、讲稿、AI 使用验证报告）在 `materials/`，不要在 `docs/` 里另起一份
- 代码注释、文档、commit message 全部使用中文，新代码保持一致

## 常用命令

```bash
# 后端依赖（唯一依赖清单在 backend/requirements.txt）
cd backend && pip install -r requirements.txt

# 环境变量（模板 backend/.env.example：LLM_* / EMBEDDING_* / NEO4J_* / SQLITE_DB_PATH / UPLOAD_DIR / SECRET_KEY）
cp backend/.env.example backend/.env   # 然后编辑填入真实值

# 一键启动（仓库根目录；自动检查依赖并启动 Neo4j（可选）+ 后端 + 前端）
python start.py                  # Windows 也可双击 start.bat
python start.py --check          # 只检查环境/端口/数据库
python start.py --public         # 对外模式：打包前端并由后端 8000 单端口托管
                                 # （局域网/内网穿透，见 docs/外网访问指南.md）

# 启动后端（在 backend/ 目录下）
python -m uvicorn app.main:app --reload

# 启动前端（在 frontend-vue/ 目录下；Vite dev server :5173，代理 /api 与 /health 到 :8000）
npm install && npm run dev

# 前端 e2e（在 frontend-vue/ 目录下，需后端与前端均已启动）
npx playwright test
npx playwright test tests/profile.spec.ts --project=chromium

# 静态检查（CI 跑的就是这两条）
pip install -r backend/requirements-dev.txt
ruff check .                              # 仓库根目录执行，规则见 pyproject.toml
cd frontend-vue && npm run lint           # ESLint；npm run lint:fix 可自动修复部分问题

# 健康检查
curl http://localhost:8000/health
```

**验证手段**——没有 pytest / jest，但有成体系的替代：

| 类型 | 位置 | 说明 |
|---|---|---|
| 自动化测试套件 | `backend/tests/` | pytest（单元 + 集成 + 方言/缓存层），**零外部依赖、不碰真实库**，`cd backend && python -m pytest tests -q`（383 用例约 2–3 分钟） |
| 端到端验证脚本 | `backend/test_*.py` | 自带断言、输出 `通过 N/M`，直接 `python test_xxx.py` 运行。多数会**真写 app.db 与 Neo4j 并自清** |
| 评测脚本 | `backend/eval_*.py` | 知识抽取准确率 / ANN 对比 / 布隆过滤器等，只读，结果落 `backend/eval_data/*.json` |
| 前端 e2e | `frontend-vue/tests/*.spec.ts` | Playwright，19 个 spec |
| 静态检查 | `pyproject.toml` + `frontend-vue/eslint.config.js` | `ruff check .`（Pyflakes + 语法错误）与 `npm run lint`（ESLint error 级） |
| CI | `.github/workflows/ci.yml` | 后端 ruff + `import app.main` 冒烟；前端 lint + `vite build`。不连 Neo4j / LLM |

- ⚠️ **验证脚本直连线上库**：`app.db` 与 Neo4j 都是真实数据，脚本会真实建账号、建课、建节点。跑完务必核对是否复原（对照 `t_course` / `t_document` / `t_question` / `t_kp_embedding` 计数）
- **静态检查刻意只选"运行期才会炸"的规则**：后端 `F`（未定义名/未使用导入/变量）+ `E9`（语法错误），只覆盖 `backend/app`；前端 `no-undef` / Vue 语法错误为 error，`no-unused-vars` 因存量多先降为 warning。不要为了"零告警"启用完整 E/W 规则集
- `requirements.txt` 对版本**逐个精确锁定**，这不是洁癖：`starlette` 不锁会漂移到 1.x 导致启动崩溃（见文件内注释）。新增依赖请沿用锁定风格；仅开发/CI 用的工具放 `backend/requirements-dev.txt`
- **CI 不跑 `backend/test_*.py` 与 Playwright**：它们需要真实 Neo4j / LLM Key 且会写库，仍按 `docs/评测运行简明教程.md` 在专用环境手动执行

## 架构概览

**数据存储是两套并存**（不是"唯一 Neo4j"）：

- **关系型库（双后端）** — 默认 **SQLite**（`backend/data/app.db`），`DB_BACKEND=mysql` + `MYSQL_*` 环境变量可切换 **MySQL**（要求 ≥8.0.16）。经 [backend/app/core/sql_database.py](backend/app/core/sql_database.py) 的全局单例 `sql_db` 访问。无 ORM、手写 SQL（SQLite 方言，MySQL 后端由 [backend/app/db/dialect.py](backend/app/db/dialect.py) 在执行时翻译：`?`→`%s`、UPSERT、`datetime('now','localtime')` 等；DDL 由 `mysql_schema_statements()` 统一转换）。存用户、课程、课程成员、文档元数据、题库、作答、批改、邀请、个人资料，**以及全部向量**（`t_kp_embedding` / `t_question_embedding`）。存量数据搬迁用 `backend/scripts/migrate_sqlite_to_mysql.py`
- **Neo4j** — 经 [backend/app/core/database.py](backend/app/core/database.py) 的全局单例 `db` 访问，驱动连接在模块导入时创建。存知识图谱本体
- **Redis（可选协作层）** — [backend/app/core/cache.py](backend/app/core/cache.py)。**默认不建任何连接**：`CACHE_BACKEND=redis` 时开启 vector_index 的跨进程版本失效（写侧 INCR 版本键，检索侧一次 GET 比对，替代「多 worker 靠 TTL 收敛」）；`TASK_QUEUE=arq` 时文档处理任务进 ARQ 队列（worker：`python -m arq app.worker.WorkerSettings`，入口 [backend/app/worker.py](backend/app/worker.py)），同时「正在处理」注册表（心跳存活判定）与启动恢复分布式锁改为 Redis 共享。Redis 宕机自动降级（缓存退回 TTL、注册表退回进程内集合），功能可用
- 两者**无事务保证**，级联删除必须两侧显式清理（见"已知问题"第 7 条）

**后端**（FastAPI，分层 `api` → `services` → `core`）：

- **两家 LLM 供应商**，都走 `openai` SDK 的 OpenAI 兼容接口：
  - DeepSeek（`LLM_API_BASE`，`deepseek-chat`）—— 抽取与生成。消费方 `KnowledgeExtractor`（分块抽取实体/关系 JSON）、`QAService`（问答生成）、融合消歧
  - SiliconFlow（`EMBEDDING_API_BASE`，`BAAI/bge-m3`）—— 向量化。**DeepSeek 没有 embedding 接口，这步无法用 DeepSeek**
- 图谱模型：节点标签 **`KnowledgePoint`**；MERGE 键 **`(course_id, document_id, name)`**（同课程不同文档的同名知识点互相独立）；`kp_id` 按 (course_id, uuid) 全局唯一，**不是** MERGE key
- 关系类型是**英文 Cypher 类型**（`PRECEDES` / `CONTAINS` / `RELATED_TO` / `APPLIES_TO`），中文名存在 `relation_type` 属性里（映射见 [database.py:12](backend/app/core/database.py#L12)）。`PathRecommender` 依赖 `PRECEDES` 边做 BFS
- 鉴权已实现（JWT + `get_current_user`，口令哈希在 [core/security.py](backend/app/core/security.py)）；权限校验走 [core/permissions.py](backend/app/core/permissions.py)，分「课程成员 / 协作教师 / 可访问课程」几档，模块越权检查优先复用它。**多租户 MVP**：`t_user/t_course.tenant_id` + [core/tenancy.py](backend/app/core/tenancy.py)，`Permissions.resolve` 与可访问课程/发现/加课/邀请链路按租户过滤；平台管理员 `tenant_id=NULL` 跨租户；管理端「租户管理」可新建/启停租户并调整用户/课程归属（`require_platform_admin`），**停用租户会拦截登录与已登录请求**，默认租户 1 禁停
- 主流程：`api/courses.py` 的 upload 端点串起 解析 → 抽取 → 入图；`api/` 其余模块多为薄封装，业务逻辑在 `services/`
- **路由已全部收口到 `/api/v1/...`**；`/api/auth`、`/api/kg` 仅作为 deprecated 别名保留一版（不进 OpenAPI），新代码只写 `/api/v1`

**RAG 问答**：手写链路，**未使用任何 RAG 框架**（`langchain` / `chromadb` 已从 requirements 移除，历史代码从未 import）。链路细节见下节。

**前端**：`frontend-vue/`（Vue3 + Vite + Pinia + Element Plus），约 2.3 万行，是当前唯一前端。Streamlit 原型已从仓库移除。

**AI 网关与用量控制**：所有 OpenAI 兼容调用必须经 [core/ai_gateway.py](backend/app/core/ai_gateway.py)，SDK 内重试统一关闭；网关分类异常、只对可恢复传输错误做指数退避，并逐次记录 `t_ai_usage`（失败也计请求数，缓存命中不记账）。[core/usage.py](backend/app/core/usage.py) 的 ContextVar 携带 user/course/tenant（缺 tenant 时自动归属）；`AI_*_DAILY_TOKEN_LIMIT` 与 `AI_*_REQUESTS_PER_MINUTE` 支持全局/租户/课程/用户限额，默认 0 不限额，启用后 fail-closed。流式建连显式传 usage context，真实 token 在流结束后记一次。管理端 `/api/v1/admin/usage` 查看。原 Git 孤岛模块已删除，`langchain`/`chromadb` 死依赖已清理。

## RAG 检索链路（改问答必读）

`QAService.ask_with_sources()`（[qa_service.py](backend/app/services/qa_service.py)）是唯一入口，返回 `{answer, sources}`——`sources` 就是本次喂给 LLM 的上下文，两者必然一致。**不要改成"先 ask() 再单独检索一遍取 sources"**，那会让同一次提问把整条链路跑两遍（含两次外部 embedding 调用）。

```
问题 → EmbeddingClient.embed([问题])            ← 外部 API 调用（SiliconFlow）
     → KnowledgeEmbedder.ensure_index(cid, did)  ← 新鲜度检查，并返回该文档全部向量
     → 纯 Python 余弦排序 top_k
     → 按 kp_id 回查 Neo4j 取节点元数据
     → 拼进 QA_SYSTEM_PROMPT → DeepSeek 生成
```

要点：

1. **`ensure_index` 是懒构建 + 懒重建**：每次问答都用 Neo4j 的当前 `kp_id` 集合与 SQLite 已存集合比对，不一致才重建。这是刻意的——"有向量就跳过"是错的，重新抽取会整体更换 `kp_id`，旧向量会指向不存在的节点，而表里"非空"会让索引永不重建
2. **新鲜度比对只读 `kp_id` 列**（`get_embedding_kp_ids`），不要退回 `get_embeddings_by_document`——后者会反序列化全部向量文本，实测占该步耗时 70%
3. **向量双写 `embedding`（JSON 兼容列）+ `embedding_blob`（float32 BLOB 快读列）**，读取优先 BLOB、缺失时回落解析 JSON。检索走 [`services/vector_index.py`](backend/app/services/vector_index.py)：numpy 矩阵乘法 + 进程内缓存；`CACHE_BACKEND=redis` 时失效靠 Redis 版本键即时生效（写侧 `invalidate()` INCR、检索侧 GET 比对），否则靠 `VECTOR_CACHE_TTL`（默认 60s）收敛，Redis 宕机自动退回 TTL。实测 N=5,000 时约 0.42ms；当前规模用不上 ANN。注意缓存是**进程内**的，多 worker 部署未开 Redis 时靠 TTL 收敛，`VECTOR_CACHE_TTL=0` 可关闭
4. **索引失效粒度是整个 `(course_id, document_id)`**：教师改一个知识点描述 → 该文档全部向量删除 → 下次问答全量重算（真实外部 API 调用）。`delete_embeddings_by_document` 的 7 个调用点即失效收口
5. **未配 `EMBEDDING_API_KEY` 或调用失败时会静默退回关键词检索**（Cypher `CONTAINS`）。降级本身是对的，但断网演示时会表现为"回答变差却不报错"——排查时先看 `qa_service` 的 warning 日志

## 已知问题与陷阱

改代码时注意以下现状，这些都是实测过代码得出的结论：

1. **异步收口已完成**：纯同步 API 端点一律用 FastAPI `def` 端点（自动进线程池）；async 端点内的 LLM / Neo4j / 文件 IO 统一 `asyncio.to_thread`（`DocumentParser.parse_threaded` 是文档解析的统一线程化入口）。**新增同步阻塞调用不得在 async 端点里裸调**——要么放 `def` 端点，要么 `to_thread`
2. **静默吞异常是本项目的顽固模式**：`app/services/` 下有 15 处裸 `except ...: pass`。排查"功能静默失效"（如向量检索整条不生效却伪装成"知识库为空"、降级无日志）时优先怀疑这里
3. **`t_kp_embedding` 主键是 `(course_id, kp_id)`，`document_id` 只是普通列**；作用域索引 `idx_kp_emb_scope` 建在 `_migrate` 里而**不是** `_SCHEMA_SQL`——旧库的 `document_id` 列由 `_migrate` 的 ALTER 补齐，顺序反了会因列不存在而报错。改 schema 时注意这个顺序约束
4. **`t_question_embedding` 是题目向量的懒构建缓存，常年为空属正常**：只有教师点「自动标注」才写；批量路径默认 `only_missing=True` 会跳过已挂知识点的题。**空表 ≠ 功能失效**——知识点标注的向量召回层查的是 `t_kp_embedding`，题目向量是现场 embed 的
5. **`langchain` / `langchain-community` / `chromadb` 是从未 import 的死依赖**。判定"要不要引入 RAG 框架"时的已知约束：当前规模（最大文档 69 条向量）用不上 ANN，且 `docs/论文算法复现实验.md` 里对比实验的价值恰恰建立在"检索是自己实现的"之上
6. **关系类型的 f-string 插值有白名单兜底**：`create_relationship` 把 `rel_type` 拼进 Cypher（Neo4j 不支持参数化关系类型），但先经 `VALID_RELATION_TYPES` 校验、非法回退 `RELATED_TO`。改这段时**不要移除白名单**。删除关系已改走 `elementId`，不再传 `rel_type`
7. **跨库级联清理容易漏**：删除课程/文档要同时清 Neo4j 图谱与 SQLite 的多张子表（向量、学习记录、收藏、作答、题目向量…）。`delete_questions_by_document` 是范例——子表按 `question_id` 子查询清理，且**必须排在 `DELETE FROM t_question` 之前**。新增子表时记得挂进对应级联点

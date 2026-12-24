# 基于 AIGC 的课程知识图谱智能构建与学习导航系统

> A10 服务外包大赛参赛项目：课程文档 → LLM 知识抽取 → Neo4j 知识图谱 → 图谱可视化 / RAG 智能问答 / 学习路径推荐 / 题库练习

![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)
![Vue](https://img.shields.io/badge/Vue-3.5-42b883?logo=vuedotjs&logoColor=white)
![Neo4j](https://img.shields.io/badge/Neo4j-5.x-008CC1?logo=neo4j&logoColor=white)
![MySQL](https://img.shields.io/badge/MySQL-8.0.16+-4479A1?logo=mysql&logoColor=white)
![Alembic](https://img.shields.io/badge/Alembic-1.20-6BA81E?logoColor=white)

## 项目简介

系统面向 **教师 / 学生 / 管理员** 三种角色，把课程资料（PDF / DOCX / TXT / Markdown）自动转换为可视化的课程知识图谱，并在图谱之上提供智能问答、学习路径推荐、题库练习与教学监测。

核心链路：

```
课程文档 → 文档解析 → 分块 → LLM 抽取知识点与关系 → Neo4j 知识图谱
                                                        ├── G6 图谱可视化 / 编辑
                                                        ├── RAG 智能问答（bge-m3 + DeepSeek）
                                                        ├── 学习路径 / 前置知识推荐
                                                        └── 试题自动挂载知识点
```

## 核心功能

### 教师端

- **课程管理**：创建课程、加入码、邀请链接、成员审批；协作教师共同维护图谱
- **文档管理**：单个 / 批量上传 PDF、DOCX、TXT、MD（≤ 50 MB），在线预览，抽取失败可重试
- **知识抽取**：LLM 自动抽取实体（概念 / 定理 / 公式 / 方法）与四类关系（`CONTAINS` / `RELATED_TO` / `APPLIES_TO` / `PRECEDES`）
- **图谱编辑**：AntV G6 力导向图，支持缩放、拖拽、搜索高亮，节点 / 关系的手工增删改
- **题库**：手动出题、批量导入（预览后提交）、试题自动挂载知识点、主观题批改
- **学习监测**：查看学生进度与班级统计

### 学生端

- **课程中心**：按加入码或邀请加入课程，浏览已加入 / 可发现课程
- **文档阅读**：内置 PDF / DOCX 在线阅读器，联动展示该文档的知识点
- **图谱浏览**：查看课程知识图谱、知识点详情、前置知识
- **智能问答**：基于图谱的 RAG 问答，回答附带参考知识点来源
- **学习路径**：按已掌握知识点推荐下一步，或生成到目标知识点的学习路径
- **练习**：做题、错题本、收藏、学习进度与统计

### 管理员端

- **平台治理**：用户管理（启停 / 角色 / 重置密码）、课程治理与转移、资源清理
- **系统监控**：真实请求量、响应耗时与错误统计；AI token 用量账本（按场景/用户/课程分组，只记录不估算金额）；审计日志
- **知识融合**：文档级实体消歧候选扫描、人工审核、应用与撤销

### 界面与体验

- **响应式**：平板自动收起侧栏、手机端抽屉导航，弹窗与表格卡片在 390px 视口不溢出
- **深色模式**：跟随系统 / 浅色 / 深色三态切换，登录页、注册页与顶栏均可切换并持久化
- **首屏性能**：Element Plus 按需引入、G6 / ECharts 路由懒加载，首屏 JS/CSS 约 634 KB（gzip 约 197 KB）
- **无障碍**：跳过导航、抽屉焦点陷阱与归还、`aria-label`、减动效支持

## 技术栈

| 层次 | 技术 |
|---|---|
| 后端 | Python 3.12+、FastAPI 0.115、Uvicorn、Pydantic、PyJWT、Alembic（迁移） |
| 前端 | Vue 3.5、Vite 7、Pinia、Vue Router、Element Plus、Tailwind CSS 4 |
| 图谱可视化 | AntV G6 5、ECharts 5 |
| 图数据库 | Neo4j（`KnowledgePoint` 节点 + 英文关系类型，`neo4j` 驱动 5.27） |
| 关系型数据库 | MySQL 8.0.16+（默认，手写 SQL、无 ORM，Alembic 管理表结构）；SQLite 可零安装回退 |
| LLM | DeepSeek `deepseek-chat`（OpenAI 兼容接口） |
| Embedding | SiliconFlow `BAAI/bge-m3`（1024 维，OpenAI 兼容接口） |
| 文档解析 | PyPDF2、pdfplumber、python-docx |
| 测试 | 后端 pytest 套件（243 用例）、自带断言脚本、评测脚本、Playwright 端到端测试 |
| 工程化 | ruff（后端静态检查）、ESLint（前端）、GitHub Actions CI（静态检查 + 构建） |

> DeepSeek 不提供 embedding 接口，因此向量化单独使用 SiliconFlow；两者均通过 `openai` SDK 的兼容接口调用。

## 系统架构

```mermaid
flowchart LR
    U[教师 / 学生 / 管理员] --> FE[Vue 3 前端<br/>:5173]
    FE -->|/api、/health 代理| BE[FastAPI 后端<br/>:8000]
    BE -->|用户 / 课程 / 文档元数据<br/>题库 / 学习记录 / 向量| DB[(MySQL<br/>默认；SQLite 可回退)]
    BE -->|知识点与关系| NEO[(Neo4j)]
    BE -->|知识抽取 / RAG 生成| LLM[DeepSeek API]
    BE -->|问题与知识点向量化| EMB[SiliconFlow bge-m3]
```

## 目录结构

```
知识图谱AI分析/
├── backend/                     # FastAPI 后端
│   ├── app/
│   │   ├── api/                 # 路由层（auth/courses/documents/graph/qa/questions/admin…）
│   │   ├── core/                # 配置、关系库/Neo4j 单例、鉴权、权限、存储、监控
│   │   ├── db/                  # 连接适配、schema、Alembic 迁移调度
│   │   ├── services/            # 业务层（抽取、RAG、路径推荐、题库、知识融合…）
│   │   ├── utils/               # 文本预处理
│   │   └── main.py              # 应用入口与路由注册
│   ├── data/                    # SQLite 回退库 / uploads / sample_docs（不入库，自动创建）
│   ├── migrations/              # Alembic 迁移（0001_baseline + 后续 revision）
│   ├── alembic.ini              # Alembic 配置（URL 由应用注入）
│   ├── test_*.py                # 端到端验证脚本（自带断言）
│   ├── eval_*.py                # 评测脚本（抽取准确率、ANN、题库召回…）
│   ├── eval_data/               # 评测结果 JSON
│   ├── tests/                   # pytest 单元/集成测试（临时 SQLite，隔离）
│   ├── scripts/                 # 数据准备、迁移、init_db.py 等运维脚本
│   ├── requirements.txt         # 后端运行依赖（版本精确锁定）
│   ├── requirements-dev.txt     # 仅开发/CI 用（ruff、pytest 等）
│   └── .env.example             # 环境变量模板
├── frontend-vue/                # Vue 3 前端（当前唯一前端）
│   ├── src/
│   │   ├── api/                 # 接口封装与响应解包
│   │   ├── components/          # 按域分：teacher / student / reader / course / admin
│   │   ├── composables/         # 组件配套逻辑（图谱编辑、题库、监测…）
│   │   ├── router/              # 路由与角色守卫
│   │   ├── stores/              # Pinia 状态
│   │   ├── views/               # 教师端 / 学生端 / 课程中心 / 管理员端
│   │   └── main.js
│   ├── tests/                   # Playwright 端到端测试（14 个 spec）
│   ├── vite.config.js           # 开发代理 /api、/health → :8000
│   ├── eslint.config.js         # ESLint 扁平配置
│   └── playwright.config.ts
├── .github/workflows/ci.yml     # CI：ruff + 导入冒烟 + ESLint + 生产构建
├── pyproject.toml               # ruff 配置（不声明运行期依赖）
├── docs/                        # 设计与评测文档（完整索引见 docs/README.md）
├── materials/                   # 答辩与提交材料：PPT、讲稿、AI 使用报告
├── tools/md2tex.py              # Markdown → LaTeX 辅助脚本（生成 docs/*.tex）
├── CLAUDE.md                    # 面向开发者的代码库说明
└── README.md
```

## 快速开始

### 一键启动（推荐）

仓库根目录的 `start.py` 会把环境检查、依赖安装、Neo4j（可选）、后端、前端串起来：

```bash
# Windows：双击 start.bat，或在根目录执行
python start.py

# macOS / Linux
./start.sh
```

- 启动成功后打开 <http://127.0.0.1:5173>；
- 前后端已在运行时自动复用，只补启动缺失的一端；
- 关系型数据库默认 MySQL：库不存在时后端自动建库，表结构由 Alembic 迁移；没有 MySQL 时把 `DB_BACKEND` 改为 `sqlite` 即可零安装运行；
- Neo4j 可用时脚本会复用/尝试启动本地实例；不可用时仍会启动前后端，只降级图谱相关功能；
- 环境检查：`python start.py --check`；仅前端/仅后端：`--frontend-only` / `--backend-only`。
- 手机 / 平板访问：`python start.py --lan`，与电脑连接同一 Wi-Fi 后打开终端打印的 `http://<局域网IP>:5173`（首次可能需在系统防火墙允许 Node.js / Python 入站）。

完整参数与数据库行为见 [docs/一键启动说明.md](docs/一键启动说明.md)。

### 让别人（局域网 / 外网）访问

系统默认只监听本机。要让别人的电脑用浏览器访问，先把前端打包、由后端 8000 端口**同源**提供（只需暴露一个端口）：

```bash
python start.py --public        # 打包前端 + 启动后端（监听 0.0.0.0:8000）
```

- **同一局域网**：按终端提示访问 `http://<你的局域网IP>:8000`，并在 Windows 防火墙放行 8000；
- **外网（无需公网 IP）**：另开终端运行内网穿透客户端，指向 `http://127.0.0.1:8000`（cloudflared / cpolar / natapp / frp 等）；
- 隧道选型、云服务器长期部署与公网暴露前的安全检查清单见 [docs/外网访问指南.md](docs/外网访问指南.md)。

### 环境要求

- Python 3.12+（3.13 也可用；requirements 已按版本选择 numpy）
- Node.js 20.19+ 或 22.12+（Vite 7 要求）
- MySQL 8.0.16+（默认关系库；库会自动创建。没有 MySQL 时可用 `DB_BACKEND=sqlite` 回退）
- 本地或远程 Neo4j 5.x 及以上实例（无需 APOC 插件，启动后由后端幂等初始化约束）

### 手动启动：1. 启动后端

```bash
cd backend

# 安装依赖（版本均已锁定，请勿随意升级 starlette）
pip install -r requirements.txt

# 配置环境变量
cp .env.example .env        # Windows: copy .env.example .env
# 编辑 .env，填入 LLM / Embedding / Neo4j / SECRET_KEY 的真实值

# 启动（在 backend/ 目录下执行）
python -m uvicorn app.main:app --reload
```

- 接口文档：<http://localhost:8000/docs>
- 健康检查：`curl http://localhost:8000/health` → `{"status":"ok"}`（只表示进程存活，不查库，避免图库故障拖慢登录页）
- 依赖检查：`curl http://localhost:8000/health/deps` → 关系型数据库（MySQL / SQLite）/ Neo4j 的真实连通状态（允许较慢，供运维使用；依赖不可用时返回 `status=degraded` 而非 500）
- 表结构在首次启动时自动初始化（`sql_db.init_tables()`：MySQL 自动建库 + Alembic `upgrade head`，SQLite 自动建文件），**克隆仓库后无需手工建库建表**

### 数据库初始化与迁移（可选，后端启动会自动做）

默认关系库是 MySQL：库不存在时后端会 `CREATE DATABASE IF NOT EXISTS`，表结构由 **Alembic** 迁移。需要手动初始化或核对版本时：

```bash
cd backend
python scripts/init_db.py --check     # 只读：库是否存在 / 当前 schema 版本
python scripts/init_db.py             # 备份(SQLite) + 建库 + 迁移 + 引导账号
python -m alembic current             # 当前 revision（新库为 0001_baseline）
python -m alembic revision -m "说明"  # 新增 schema 变更（无 ORM，需手写）
```

- 旧库（有业务表但无 `alembic_version`）会在启动时先跑一次旧迁移对齐结构，再自动 `stamp` 到基线；不会重建或清空数据。
- 没有 MySQL 时：`.env` 设 `DB_BACKEND=sqlite`，改用零安装的 SQLite 文件库。
- MySQL 模式下的启动自动文件备份不生效，正式备份用 `mysqldump kgqa > backup.sql`。

### 手动启动：2. 启动前端

```bash
cd frontend-vue
npm install
npm run dev        # http://localhost:5173
```

Vite 开发服务器已将 `/api` 与 `/health` 代理到 `http://localhost:8000`，无需额外配置跨域。

生产构建：

```bash
npm run build      # 输出 dist/
```

### 3. 登录账号

引导账号在**后端首次启动时自动创建**：

| 用户名 | 角色 | 口令来源 |
|---|---|---|
| `sysadmin` | 管理员 | `DEFAULT_ADMIN_USERNAME` / `DEFAULT_ADMIN_PASSWORD` |
| `admin` | 教师 | `DEFAULT_TEACHER_PASSWORD`（用户名固定） |

若未配置上述环境变量，系统会随机生成 16 位口令并**只在启动日志中打印一次**，同时要求首次登录后立即改密。学生账号通过注册页（`/register`）创建，默认角色为 `student`；**教师注册需要 `.env` 里的 `TEACHER_INVITE_CODE`**，未配置时该通道关闭（教师改由管理员在「用户管理」中创建或提升角色）。

认证安全约定：同一用户名 + 直连 IP 连续登录失败 8 次锁定 10 分钟（HTTP 429）；`must_change_password=1` 时后端会拒绝除改密/个人资料等白名单外的业务接口；改密、登出、禁用、改角色都会递增 `t_user.token_version`，旧 JWT 立即失效（HTTP 401）。

### 环境变量说明

| 变量 | 说明 |
|---|---|
| `LLM_API_KEY` / `LLM_API_BASE` / `LLM_MODEL` | DeepSeek 抽取与问答生成 |
| `EMBEDDING_API_KEY` / `EMBEDDING_API_BASE` / `EMBEDDING_MODEL` | SiliconFlow `BAAI/bge-m3` 向量化；未配置时 RAG 退回关键词检索 |
| `NEO4J_URI` / `NEO4J_USER` / `NEO4J_PASSWORD` | Neo4j 连接。**代码里没有任何默认口令**，缺 `NEO4J_PASSWORD` 时图谱相关接口走降级路径并在启动日志告警 |
| `DB_BACKEND` | `mysql`（默认）/ `sqlite`。MySQL 模式会自动建库并执行 Alembic 迁移 |
| `MYSQL_HOST` / `MYSQL_PORT` / `MYSQL_USER` / `MYSQL_PASSWORD` / `MYSQL_DATABASE` | MySQL 连接（默认 `127.0.0.1:3306`、`kgqa`）。要求 MySQL ≥ 8.0.16；账号需有建库/建表权限 |
| `SQLITE_DB_PATH` | SQLite 路径（`DB_BACKEND=sqlite` 时生效），默认 `./data/app.db`（相对 `backend/`）。**建议指向仓库外**（如 `../../kg-data/app.db`）：历史提交曾跟踪过该文件，`git switch/checkout` 会静默覆盖被忽略的同名文件（详见 `docs/问题修复记录.md` 第 7 条） |
| `UPLOAD_DIR` | 课程文档上传目录 |
| `SECRET_KEY` | JWT 签名密钥，长度 ≥ 32。未配置时回落到本地随机密钥文件 `backend/data/.secret_key`（不纳入版本库），**删除它会让所有已登录 token 失效** |
| `SECRET_KEY_FILE` | 可选，本地随机密钥文件的位置 |
| `APP_ENV` | `dev`（默认）/ `production`。`production` 要求 `SECRET_KEY` 必须来自环境变量，否则启动失败 |
| `CORS_ORIGINS` | 允许跨域的前端地址，逗号分隔，默认 `http://localhost:5173,http://127.0.0.1:5173`；生产环境请填实际域名，不要用 `*` |
| `LOG_LEVEL` | 日志级别，默认 `INFO`（`DEBUG` / `INFO` / `WARNING` / `ERROR`） |
| `MIN_PASSWORD_LENGTH` | 注册与改密的最小密码长度，默认 `6`（不会低于 6） |
| `TEACHER_INVITE_CODE` | 教师注册邀请码。**不配置 = 教师自助注册关闭**（学生注册不受影响，教师由管理员创建/提升） |
| `AUTO_BACKUP` / `AUTO_BACKUP_KEEP` | 启动前自动备份开关（默认 `1`）与保留份数（默认 `10`），快照写入 `backend/backup/auto/` |
| `DEFAULT_ADMIN_*` / `DEFAULT_TEACHER_PASSWORD` | 可选，固定引导账号口令 |

## 数据存储

系统使用 **关系型数据库 + Neo4j**：

| 存储 | 内容 |
|---|---|
| **MySQL**（默认；`DB_BACKEND=sqlite` 时可回退到 `backend/data/app.db`） | 用户、课程、课程成员、邀请、文档元数据、题库、作答与批改、学习记录、收藏、个人资料，以及知识点 / 题目向量 |
| **Neo4j** | `KnowledgePoint` 节点及其关系。MERGE 键为 `(course_id, document_id, name)`；关系类型为英文 Cypher 类型（`PRECEDES` / `CONTAINS` / `RELATED_TO` / `APPLIES_TO`），中文名存于 `relation_type` 属性 |

关系库的表结构由 **Alembic** 管理：`0001_baseline`（当前结构基线）→ `0002_ai_usage`（AI 用量账本）→ `0003_tenants`（多租户）。新变更在 `versions/` 下追加 revision；旧库（有业务表但无 `alembic_version`）会在启动时先跑一次旧的幂等迁移对齐结构，再自动 `stamp` 到最新版本。

- **多租户 MVP**：`tenants` 表 + `t_user.tenant_id` / `t_course.tenant_id`；跨租户的课程详情、公开课发现、加课码/申请/邀请一律拒绝。平台管理员 `tenant_id=NULL` 可跨租户治理。管理端「租户管理」页支持新建/启停租户、调整用户与课程归属；**停用租户后该租户账号立即无法登录，已登录会话在下一次请求被拒绝**，默认租户 1 禁止停用。管理端全平台查询仍是明确的 MVP 例外。
- **AI 用量账本**：`t_ai_usage` 记录每条真实 LLM / Embedding 调用的 token（含 user/course/document/operation/source；上游未返回 usage 时 `reported=0`，不伪造 0）。

两者之间没有分布式事务，删除课程 / 文档时需要在两侧显式级联清理。SQLite 库文件与上传文件均不纳入版本库。

> ⚠️ **权限与文件保护的两条约定**（阶段 0/1 建立，改动部署方式时注意）：
> 1. **SQLite 库建议放在仓库外**（`SQLITE_DB_PATH=../../kg-data/app.db`）。历史提交曾跟踪过
>    `backend/data/app.db`，`git switch/checkout` 会静默覆盖被 `.gitignore` 忽略的同名文件，
>    已造成一次本地数据丢失（`docs/问题修复记录.md` 第 7 条）。
> 2. `backend/data/.secret_key` 是未配置 `SECRET_KEY` 时自动生成的本地 JWT 密钥（同样不纳入版本库）；
>    换机器或删除该文件后，所有已签发的 token 都会失效，需要重新登录。

## 核心链路说明

### 知识抽取

1. 文档解析为纯文本（PDF / DOCX / TXT / MD）
2. 按约 6000 tokens、400 tokens 重叠分块，并发调用 DeepSeek
3. 每个分块输出实体 / 关系 JSON，经去重、非法端点过滤后写入 Neo4j
4. 抽取提示词中注入学科分类树与关系模式（本体约束抽取）

在四个真实课程章节（105,578 字符 / 189 实体 / 214 关系）上的关系主指标 F1 为 **0.8663 / 0.9079 / 0.8785 / 0.9153，均值 0.8920**，高于赛题 70% 验收线。完整方法与原始数据见 [知识抽取准确率测试报告](docs/知识抽取准确率测试报告.md)。六文档答辩版扩展到 **6 章 / 3 门课程 / 5 轮 / 人工抽样 / PDF 独立验证**：**v1.9.1 本体扩展版**关系 F1 均值 **0.8263**、人工抽样 **100%**（95% CI 下界 96.3%），见 [知识抽取准确率测试报告（六文档答辩版）](docs/知识抽取准确率测试报告_六文档答辩版.md)；**v1.8 原 Prompt 无偏复测**整体 F1 **0.7168 / pooled 0.7635**，D1–D4 达标、D5/D6 未达标，见 [六文档 v1.8 复测](docs/知识抽取准确率测试报告_六文档_v1.8.md)。

### RAG 问答

```
问题 → SiliconFlow 向量化 → 与该文档全部知识点向量做余弦排序（top_k）
     → 按 kp_id 回查 Neo4j 获取节点元数据 → 拼入提示词 → DeepSeek 生成
```

返回的 `sources` 就是本次实际喂给模型的上下文，保证答案与引用一致。向量在 `t_kp_embedding` 中双写：`embedding`（JSON，兼容旧数据）与 `embedding_blob`（float32 BLOB，检索快路径）；检索由 `services/vector_index.py` 做 numpy 矩阵运算并带 60 秒进程内缓存，文档重新抽取导致 `kp_id` 变化时会自动重建索引。21 题问答测试集与结果见 [问答测试集](docs/问答测试集.md)。

## 验证与评测

项目没有 pytest / jest，使用自带断言的脚本来验证：

```bash
# 后端端到端验证（在 backend/ 目录下执行，输出 通过 N/M）
python test_pipeline.py

# 知识抽取准确率评测（只读，结果写入 eval_data/）
python eval_accuracy.py

# 前端端到端测试（需后端与前端均已启动）
cd frontend-vue
npx playwright test
npx playwright test tests/profile.spec.ts --project=chromium
```

静态检查（CI 执行的就是这些，不依赖数据库与外部 API）：

```bash
# 后端：Pyflakes + 语法错误，配置见 pyproject.toml
pip install -r backend/requirements-dev.txt
ruff check .

# 前端：ESLint error 级规则，配置见 frontend-vue/eslint.config.js
cd frontend-vue && npm run lint

# 生产构建冒烟
npm run build
```

- 后端共 **74 个 `test_*.py`** 验证脚本与 **13 个 `eval_*.py`** 评测脚本；前端有 **15 个 Playwright spec**
- **CI**（[.github/workflows/ci.yml](.github/workflows/ci.yml)）在每次 push / PR 执行：后端 ruff + `import app.main` 冒烟，前端 ESLint + `vite build`
- ⚠️ 多数验证脚本会**真实写入** `app.db` 与 Neo4j（创建账号、课程、节点后自行清理）。建议在专用环境运行，跑完核对数据是否复原；因此它们**不放进 CI**
- 评测运行步骤见 [评测运行简明教程](docs/评测运行简明教程.md)

## 文档索引

| 文档 | 内容 |
|---|---|
| [需求规格说明书](docs/需求规格说明书.md) | 功能与非功能需求 |
| [需求分析质量验证报告](docs/需求分析质量验证报告.md) | 需求文档质量评分、追溯覆盖、缺陷清单与放行条件 |
| [系统使用说明文档](docs/系统使用说明文档.md) | 三种角色的操作流程 |
| [交付说明](docs/交付说明.md) | 环境依赖、启动、数据与测试账号 |
| [数据库设计](docs/数据库设计.md) | 关系型表（MySQL 默认 / SQLite 回退）、Alembic 迁移机制与 Neo4j 图模型 |
| [知识抽取准确率测试报告](docs/知识抽取准确率测试报告.md) | 四章基线 / 归因 / 迭代 / 复测全流程 |
| [知识抽取准确率测试报告（六文档答辩版）](docs/知识抽取准确率测试报告_六文档答辩版.md) | v1.9.1 本体扩展：六章 / 三课程 / 5 轮 / 人工抽样 / PDF 独立验证；含评委问答 |
| [知识抽取准确率测试报告（六文档 v1.8 复测）](docs/知识抽取准确率测试报告_六文档_v1.8.md) | v1.8 原 Prompt 无偏复测：整体 0.7168 / pooled 0.7635，D5/D6 未达标 |
| [提示词工程完整记录](docs/提示词工程完整记录.md) | 抽取与问答提示词迭代过程 |
| [问答测试集](docs/问答测试集.md) | 21 题 RAG 测试用例与结果 |
| [题库功能说明](docs/题库功能说明.md) | 组题、导入、判分与作用域 |
| [知识点自动标注设计](docs/知识点自动标注设计.md) | 试题自动挂载知识点的算法与降级策略 |
| [主观题与批改设计](docs/主观题与批改设计.md) | 填空 / 解答题与教师批改 |
| [文档级知识融合与实体消歧实施报告](docs/文档级知识融合与实体消歧实施报告.md) | 候选扫描、审核、应用与撤销 |
| [论文算法复现实验](docs/论文算法复现实验.md) | 召回 / ANN 排序 / 去重对比实验 |
| [问题修复记录](docs/问题修复记录.md) | 真实缺陷的定位与修复过程 |
| [前端响应式与无障碍规范](docs/前端响应式与无障碍规范.md) | 响应式断点、深色主题、键盘焦点与首屏性能约定 |
| [评测运行简明教程](docs/评测运行简明教程.md) | 三步跑通抽取准确率评测 |

完整文档索引（按需求 / 设计 / 评测 / 交付 / 过程记录分类）见 [`docs/README.md`](docs/README.md)；答辩 PPT、讲稿与 AI 使用验证报告见 [`materials/`](materials/)。

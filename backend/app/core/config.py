"""
应用全局配置管理
"""
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

# 后端根目录（backend/）。用于把 .env 与相对路径锚定到固定位置，
# 避免因启动时工作目录不同而导致读错 .env 或数据目录漂移。
BASE_DIR = Path(__file__).resolve().parent.parent.parent  # backend/

# 显式指定 .env 路径，不依赖 find_dotenv 的向上搜索（防止误拾取上级目录的其他 .env）
load_dotenv(BASE_DIR / ".env")


def _resolve_path(value: str) -> str:
    """把 .env 中的相对路径解析为基于 backend/ 的绝对路径；已是绝对路径则原样返回。"""
    p = Path(value)
    if not p.is_absolute():
        p = BASE_DIR / p
    return str(p.resolve())


# ---- 密钥管理（阶段 1B）----
# 历史上这里内置过真实的图库口令与固定的 JWT 兜底密钥（口令与密钥本体已从源码移除，
# 这里不再复述）。后果是「拿到仓库 = 拿到图库口令 = 能伪造任意用户的 JWT」。现在的规则：
#   1. 不内置任何口令；缺什么由启动自检告警（见 main._audit_secrets）；
#   2. SECRET_KEY 优先取环境变量；缺失 / 过短 / 仍是历史默认值时，改用本地随机密钥文件
#      （默认 backend/data/.secret_key，可用 SECRET_KEY_FILE 覆盖）。
#      持久化的好处：重启与多 worker 共用同一密钥（否则各 worker 互不认对方的 token），
#      又不存在「公开已知密钥」；
#   3. APP_ENV=production 时若 SECRET_KEY 不是来自环境变量，启动即失败（部署必须显式配置）。
APP_ENV: str = (os.getenv("APP_ENV", "dev") or "dev").strip().lower()
MIN_SECRET_KEY_LEN = 32
_LEGACY_DEFAULT_SECRET = "please-set-a-random-secret-key-of-at-least-32-bytes"
_SECRET_FILE = Path(os.getenv("SECRET_KEY_FILE") or (BASE_DIR / "data" / ".secret_key"))


def _load_secret_key() -> tuple[str, str]:
    """返回 (密钥, 来源)。来源 ∈ {"env", "local-file", "ephemeral"}。"""
    raw = (os.getenv("SECRET_KEY") or "").strip()
    if len(raw) >= MIN_SECRET_KEY_LEN and raw != _LEGACY_DEFAULT_SECRET:
        return raw, "env"

    # 环境变量不合规：用本地随机密钥文件（首次生成，尽量收紧权限）
    try:
        _SECRET_FILE.parent.mkdir(parents=True, exist_ok=True)
        saved = _SECRET_FILE.read_text(encoding="utf-8").strip() if _SECRET_FILE.exists() else ""
        if len(saved) < MIN_SECRET_KEY_LEN:
            saved = secrets.token_urlsafe(48)
            _SECRET_FILE.write_text(saved, encoding="utf-8")
            try:
                os.chmod(_SECRET_FILE, 0o600)
            except OSError:
                pass
        return saved, "local-file"
    except OSError:
        # 只读文件系统等极端场景：退化为进程内随机密钥。
        # 重启后旧 token 全部失效（可接受），但绝不回退到公开的固定值。
        return secrets.token_urlsafe(48), "ephemeral"


class Settings:
    PROJECT_NAME: str = "课程知识图谱智能构建系统"

    VERSION: str = "1.0.0"

    # LLM API 配置（推荐 DeepSeek）
    LLM_API_KEY: str = os.getenv("LLM_API_KEY", "your-api-key-here")
    LLM_API_BASE: str = os.getenv("LLM_API_BASE", "https://api.deepseek.com/v1")
    LLM_MODEL: str = os.getenv("LLM_MODEL", "deepseek-chat")
    # 知识抽取要求模型直接输出 JSON：开启后请求携带 response_format=json_object，
    # 从源头减少「夹带说明文字/代码块」导致的解析失败。
    # 个别 OpenAI 兼容供应商不支持该参数，抽取器会自动回退普通模式（只回退一次）。
    LLM_JSON_MODE: bool = (
        os.getenv("LLM_JSON_MODE", "1").strip().lower() not in ("0", "false", "no", "off")
    )

    # Embedding API 配置（RAG 向量检索；DeepSeek 无 embedding 接口，改用 SiliconFlow BAAI/bge-m3）
    EMBEDDING_API_KEY: str = os.getenv("EMBEDDING_API_KEY", "")
    EMBEDDING_API_BASE: str = os.getenv("EMBEDDING_API_BASE", "https://api.siliconflow.cn/v1")
    EMBEDDING_MODEL: str = os.getenv("EMBEDDING_MODEL", "BAAI/bge-m3")

    # Neo4j 图数据库配置
    NEO4J_URI: str = os.getenv("NEO4J_URI", "bolt://localhost:7687")
    NEO4J_USER: str = os.getenv("NEO4J_USER", "neo4j")
    # 刻意**不内置任何默认口令**：此前这里是真实口令，等于把图库交给所有拿到仓库的人。
    # 缺失时图库连接会失败（问答/图谱接口按既有降级路径处理），并在启动自检里告警。
    NEO4J_PASSWORD: str = os.getenv("NEO4J_PASSWORD", "")

    # SQLite 关系型数据库配置（第一阶段，第二阶段迁移 MySQL）
    # 锚定到 backend/ 目录，消除“从哪个目录启动”导致的路径漂移
    SQLITE_DB_PATH: str = _resolve_path(os.getenv("SQLITE_DB_PATH", "./data/app.db"))

    # ---- 关系型数据库后端选择（双后端支持）----
    # DB_BACKEND=sqlite（默认，行为与历史完全一致）| mysql。
    # 选 mysql 时需同时配置 MYSQL_* 五项；表结构由 app/db/dialect.py 把
    # SQLite DDL 自动翻译为 MySQL 方言（ENGINE=InnoDB / utf8mb4），
    # 存量数据用 scripts/migrate_sqlite_to_mysql.py 一次性搬迁。
    DB_BACKEND: str = (os.getenv("DB_BACKEND", "sqlite") or "sqlite").strip().lower()

    # MySQL 连接配置（仅 DB_BACKEND=mysql 时生效）
    MYSQL_HOST: str = os.getenv("MYSQL_HOST", "127.0.0.1")
    MYSQL_PORT: int = int(os.getenv("MYSQL_PORT", "3306") or 3306)
    MYSQL_USER: str = os.getenv("MYSQL_USER", "root")
    # 刻意不内置默认口令（与 NEO4J_PASSWORD 同一纪律）
    MYSQL_PASSWORD: str = os.getenv("MYSQL_PASSWORD", "")
    MYSQL_DATABASE: str = os.getenv("MYSQL_DATABASE", "kgqa")

    # ---- Redis 协作层（可选；详见 app/core/cache.py 的说明表）----
    # 默认 memory/local：不建立任何 Redis 连接，行为与历史完全一致。
    REDIS_URL: str = os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0")
    # CACHE_BACKEND=redis：vector_index 缓存失效跨进程即时生效（版本键比对）
    CACHE_BACKEND: str = (os.getenv("CACHE_BACKEND", "memory") or "memory").strip().lower()
    # TASK_QUEUE=arq：文档处理任务进 ARQ 队列（worker 独立进程：python -m arq app.worker.WorkerSettings）
    TASK_QUEUE: str = (os.getenv("TASK_QUEUE", "local") or "local").strip().lower()

    # ---- 启动前自动备份（数据保障）----
    # 每次启动在 init_tables()（一串幂等迁移，属写操作）之前留一份库快照，
    # 轮转只保留最近 AUTO_BACKUP_KEEP 份。为什么必须有：
    # 本项目的库曾被 git checkout「静默覆盖」过一次（历史提交跟踪过 app.db），
    # 而迁移本身也可能写坏数据 —— 两类事故都靠「最近一次启动时的快照」回退。
    # 备份目录默认 backend/backup/auto（backend/backup/ 已在 .gitignore 中）。
    AUTO_BACKUP: bool = (
        os.getenv("AUTO_BACKUP", "1").strip().lower() not in ("0", "false", "no", "off")
    )
    AUTO_BACKUP_KEEP: int = max(1, int(os.getenv("AUTO_BACKUP_KEEP", "10") or 10))
    BACKUP_DIR: str = _resolve_path(os.getenv("BACKUP_DIR", "./backup"))

    # ---- 定时备份（见 core/backup.py；进程内后台任务，首次执行在一个完整间隔之后）----
    # 多 worker 部署只建议在一个进程开启（否则多个进程同时备份），或改用外部定时任务
    # 直接调用 backup.create_backup("scheduled")。
    BACKUP_SCHEDULE_ENABLED: bool = (
        os.getenv("BACKUP_SCHEDULE_ENABLED", "1").strip().lower()
        not in ("0", "false", "no", "off")
    )
    BACKUP_INTERVAL_HOURS: float = max(0.01, float(os.getenv("BACKUP_INTERVAL_HOURS", "24") or 24))
    # MySQL 模式下备份/恢复用到的客户端工具（找不到时备份接口明确报错，不静默跳过）
    MYSQLDUMP_PATH: str = os.getenv("MYSQLDUMP_PATH", "mysqldump")
    MYSQL_CLIENT_PATH: str = os.getenv("MYSQL_CLIENT_PATH", "mysql")

    # 启动恢复开关（阶段 4）：把上一进程残留的 PARSING / EXTRACTING / BUILDING 收敛为 FAILED，
    # 让教师在列表里看到失败原因并可重试（否则会永久显示「处理中」）。
    # 单 uvicorn 进程部署保持开启；多 worker 部署建议关闭，避免把另一个 worker
    # 正在处理的文档误标为失败（详见 DocumentService.reconcile_interrupted 的说明）。
    RECONCILE_ON_STARTUP: bool = (
        os.getenv("RECONCILE_ON_STARTUP", "1").strip().lower()
        not in ("0", "false", "no", "off")
    )

    # 抽取结果缓存（阶段 5'）：同一段文本 + 同一套 prompt/模型/温度只调用一次 LLM。
    # 键里包含 prompt 指纹，改 Prompt 或换模型会自动失效；只缓存成功结果。
    # EXTRACT_CACHE=0 可整体关闭（评测对照 / 排障时使用）。
    EXTRACT_CACHE: bool = (
        os.getenv("EXTRACT_CACHE", "1").strip().lower() not in ("0", "false", "no", "off")
    )
    EXTRACT_CACHE_DIR: str = _resolve_path(os.getenv("EXTRACT_CACHE_DIR", "./data/extract_cache"))

    # ---- AI 异常、重试与用量控制 ----
    AI_MAX_RETRIES: int = max(0, int(os.getenv("AI_MAX_RETRIES", "2") or 2))
    AI_RETRY_BASE_DELAY: float = max(0.0, float(os.getenv("AI_RETRY_BASE_DELAY", "0.5") or 0.5))
    AI_RETRY_MAX_DELAY: float = max(0.0, float(os.getenv("AI_RETRY_MAX_DELAY", "8") or 8))
    AI_RETRY_JITTER: float = max(0.0, float(os.getenv("AI_RETRY_JITTER", "0.2") or 0.2))

    # 每条真实 LLM/Embedding 响应写一行 t_ai_usage；抽取缓存命中不计费。
    # USAGE_RECORDING=0 可整体关闭（评测/排障时使用）。
    USAGE_RECORDING: bool = (
        os.getenv("USAGE_RECORDING", "1").strip().lower()
        not in ("0", "false", "no", "off")
    )
    # 流式问答是否请求上游返回 usage（OpenAI 兼容的 stream_options）。
    LLM_STREAM_INCLUDE_USAGE: bool = (
        os.getenv("LLM_STREAM_INCLUDE_USAGE", "1").strip().lower()
        not in ("0", "false", "no", "off")
    )
    # 0 = 不限额。token 按自然日、请求数按滚动一分钟统计；限额的优先级为
    # 全局 → 租户 → 课程 → 用户，任一维度超限即拒绝，且不会请求供应商。
    AI_GLOBAL_DAILY_TOKEN_LIMIT: int = max(0, int(os.getenv("AI_GLOBAL_DAILY_TOKEN_LIMIT", "0") or 0))
    AI_TENANT_DAILY_TOKEN_LIMIT: int = max(0, int(os.getenv("AI_TENANT_DAILY_TOKEN_LIMIT", "0") or 0))
    AI_COURSE_DAILY_TOKEN_LIMIT: int = max(0, int(os.getenv("AI_COURSE_DAILY_TOKEN_LIMIT", "0") or 0))
    AI_USER_DAILY_TOKEN_LIMIT: int = max(0, int(os.getenv("AI_USER_DAILY_TOKEN_LIMIT", "0") or 0))
    AI_GLOBAL_REQUESTS_PER_MINUTE: int = max(0, int(os.getenv("AI_GLOBAL_REQUESTS_PER_MINUTE", "0") or 0))
    AI_TENANT_REQUESTS_PER_MINUTE: int = max(0, int(os.getenv("AI_TENANT_REQUESTS_PER_MINUTE", "0") or 0))
    AI_COURSE_REQUESTS_PER_MINUTE: int = max(0, int(os.getenv("AI_COURSE_REQUESTS_PER_MINUTE", "0") or 0))
    AI_USER_REQUESTS_PER_MINUTE: int = max(0, int(os.getenv("AI_USER_REQUESTS_PER_MINUTE", "0") or 0))

    # 断点续跑（阶段 4）：解析文本与抽取结果作为「中间产物」落盘，
    # 进程重启后若产物仍在且与文件一致（sha256 校验），启动恢复就**接着跑**
    # 而不是把文档标成 FAILED。RESUME_ON_STARTUP=0 可退回「全部标失败」的旧行为。
    RESUME_ON_STARTUP: bool = (
        os.getenv("RESUME_ON_STARTUP", "1").strip().lower()
        not in ("0", "false", "no", "off")
    )
    TASK_STATE_DIR: str = _resolve_path(os.getenv("TASK_STATE_DIR", "./data/task_state"))

    # 文件上传配置
    UPLOAD_DIR: str = _resolve_path(os.getenv("UPLOAD_DIR", "./data/uploads"))
    MAX_UPLOAD_SIZE: int = 50 * 1024 * 1024  # 50MB
    MAX_BATCH_FILES: int = 20  # 单次批量上传文件数上限
    ALLOWED_EXTENSIONS: set = {".pdf", ".docx", ".txt", ".md"}

    # 头像上传配置（个人中心）。与课程文档分目录存放，避免与 course_id 目录混淆
    AVATAR_DIR: str = _resolve_path(os.getenv("AVATAR_DIR", "./data/uploads/avatars"))
    MAX_AVATAR_SIZE: int = 2 * 1024 * 1024  # 2MB
    ALLOWED_AVATAR_EXTENSIONS: dict = {
        ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".png": "image/png", ".webp": "image/webp",
    }

    # 知识提取配置
    EXTRACTION_TIMEOUT: int = 60  # 秒
    QA_TIMEOUT: int = max(1, int(os.getenv("QA_TIMEOUT", "30")))
    EMBEDDING_TIMEOUT: int = max(1, int(os.getenv("EMBEDDING_TIMEOUT", "15")))

    # 认证（JWT 签名密钥）
    # 取值优先级见文件上方 _load_secret_key()：合规环境变量 → 本地随机密钥文件 → 进程内随机。
    # SECRET_KEY_SOURCE 供启动自检提示「当前用的是哪一种」，不含密钥本体。
    SECRET_KEY, SECRET_KEY_SOURCE = _load_secret_key()

    # 生产环境硬性要求：密钥必须来自环境变量（本地文件在多实例部署下不共享，
    # 会出现「A 实例签发的 token 到了 B 实例就被判无效」）。
    if APP_ENV in ("prod", "production") and SECRET_KEY_SOURCE != "env":
        raise RuntimeError(
            "生产环境（APP_ENV=production）必须通过环境变量配置 SECRET_KEY"
            f"（长度 >= {MIN_SECRET_KEY_LEN} 的随机串），当前来源：{SECRET_KEY_SOURCE}"
        )

    # 教师注册邀请码（阶段 1A 安全收口）
    # 背景：`/api/auth/register` 原先让请求体自选 role="teacher"，任何人都能注册成教师。
    # 规则：配置了该值 → 教师注册必须携带且匹配；未配置 → **教师自助注册关闭**
    #      （学生注册不受影响；教师账号由管理员在后台创建或提升）。
    # 建议用不含空格的长随机串；它只参与服务端比较，永远不会出现在响应里。
    TEACHER_INVITE_CODE: str = (os.getenv("TEACHER_INVITE_CODE", "") or "").strip()

    # 密码最小长度（注册 / 改密。前端也会从后端读取该值，避免两边规则漂移）
    MIN_PASSWORD_LENGTH: int = max(6, int(os.getenv("MIN_PASSWORD_LENGTH", "6") or 6))

    # 跨域白名单（逗号分隔）。生产环境请配置为实际前端域名，不要使用 *。
    # 前端使用 Authorization: Bearer（localStorage），不依赖 Cookie。
    CORS_ORIGINS: str = os.getenv(
        "CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173")

    # 生产环境硬性要求：CORS 不允许通配符。前端用 Authorization: Bearer（localStorage），
    # 放开 * 等于任意站点都能带着用户浏览器里的 token 读写接口。
    if APP_ENV in ("prod", "production") and "*" in [
        o.strip() for o in CORS_ORIGINS.split(",")
    ]:
        raise RuntimeError(
            "生产环境（APP_ENV=production）不允许 CORS_ORIGINS 使用 *，请显式配置前端/访问域名"
        )

    # 接口文档开关（/docs、/redoc、/openapi.json）。开发与答辩演示默认开启；
    # 公网长期部署建议 DOCS_ENABLED=0，避免把全部接口形状公开给陌生人。
    # 注意：单端口托管前端（FRONTEND_DIST）时，关闭文档不影响 SPA 回退。
    DOCS_ENABLED: bool = (
        os.getenv("DOCS_ENABLED", "1").strip().lower()
        not in ("0", "false", "no", "off")
    )

    # ---- 学情预警阈值（教师端「学习困难学生识别与预警」，见 services/analytics/at_risk.py）----
    # 每条信号一个阈值，默认值来自教学常识（不是拟合出来的），调整不必改代码。
    # 无数据的信号不会触发：例如课程还没有知识点时进度信号直接跳过，不会把所有人判成「进度低」。
    WARNING_LOW_PROGRESS: float = max(0.0, float(os.getenv("WARNING_LOW_PROGRESS", "25") or 25))
    WARNING_INACTIVE_DAYS: float = max(0.0, float(os.getenv("WARNING_INACTIVE_DAYS", "7") or 7))
    WARNING_NOT_STARTED_DAYS: float = max(0.0, float(os.getenv("WARNING_NOT_STARTED_DAYS", "3") or 3))
    WARNING_MIN_ANSWERS: int = max(0, int(os.getenv("WARNING_MIN_ANSWERS", "5") or 5))
    WARNING_LOW_ACCURACY: float = max(0.0, float(os.getenv("WARNING_LOW_ACCURACY", "50") or 50))
    WARNING_REPEAT_WRONG: int = max(1, int(os.getenv("WARNING_REPEAT_WRONG", "2") or 2))

    # 日志级别（DEBUG/INFO/WARNING/ERROR）
    LOG_LEVEL: str = os.getenv("LOG_LEVEL", "INFO").upper()

    # ---- 运行日志与异常观测（见 core/observability.py）----
    # LOG_TO_FILE=1 时同时写轮转文件（LOG_DIR/LOG_FILE，默认 backend/logs/app.log，已在 .gitignore 中）；
    # 容器/生产环境建议开启并挂载日志卷。LOG_JSON=1 输出单行 JSON（便于采集）。
    LOG_TO_FILE: bool = (
        os.getenv("LOG_TO_FILE", "1").strip().lower() not in ("0", "false", "no", "off")
    )
    LOG_DIR: str = _resolve_path(os.getenv("LOG_DIR", "./logs"))
    LOG_FILE: str = os.getenv("LOG_FILE", "app.log")
    LOG_MAX_BYTES: int = max(1024, int(os.getenv("LOG_MAX_BYTES", str(10 * 1024 * 1024)) or 10 * 1024 * 1024))
    LOG_BACKUP_COUNT: int = max(0, int(os.getenv("LOG_BACKUP_COUNT", "5") or 5))
    LOG_JSON: bool = (
        os.getenv("LOG_JSON", "0").strip().lower() not in ("0", "false", "no", "off")
    )
    # 慢请求阈值（毫秒）：超过即打 warning 并进「慢请求」环形缓冲；<=0 关闭慢请求告警
    SLOW_REQUEST_MS: float = float(os.getenv("SLOW_REQUEST_MS", "2000") or 2000)
    # 慢 SQL 阈值（毫秒）：超过即打 warning；<=0 关闭
    SLOW_QUERY_MS: float = float(os.getenv("SLOW_QUERY_MS", "500") or 500)

    @property
    def cors_origins(self) -> list:
        """解析 CORS 白名单；配置为空时回落到本地前端地址。"""
        origins = [o.strip() for o in (self.CORS_ORIGINS or "").split(",") if o.strip()]
        return origins or ["http://localhost:5173", "http://127.0.0.1:5173"]


settings = Settings()


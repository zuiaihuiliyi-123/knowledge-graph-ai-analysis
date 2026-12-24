"""
FastAPI 应用入口
"""
import asyncio
import logging
import mimetypes
import os
import shutil
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .core.ai_gateway import AIRequestError
from .core.config import settings
from .db import dialect
from .core.usage import UsageLimitExceeded
from .core import backup, metrics, observability
from .core.database import db
from .core.sql_database import sql_db
from .services.document_service import DocumentService
from .api import (auth, courses, knowledge_graph, qa, learning_path, graph, documents,
                  learning, dashboard, favorites, teacher,
                  course_members, invites, profile, questions, practice, grading, study,
                  admin, admin_fusion, academic)

# 统一日志：控制台 + 可选轮转文件（LOG_TO_FILE / LOG_DIR / LOG_JSON），每条带 request_id
observability.configure_logging()
_logger = logging.getLogger(__name__)


def _audit_secrets() -> list[str]:
    """启动自检：列出「会造成静默降级或安全暴露」的配置问题。

    刻意只告警不阻塞启动（生产环境的 SECRET_KEY 已由 config 强制校验）：
    图谱/向量/LLM 都有既定的降级路径，缺密钥时系统仍可启动，
    但**必须让人看见**——本项目历史上多次出现「功能静默失效却被当成数据为空」。

    返回的文案里不含任何密钥本体，可以安全写进日志。
    """
    issues = []
    if settings.SECRET_KEY_SOURCE != "env":
        where = "本地密钥文件" if settings.SECRET_KEY_SOURCE == "local-file" else "进程内临时密钥"
        issues.append(
            f"SECRET_KEY 未通过环境变量配置，当前使用{where}；"
            f"部署前请在 .env 配置长度 >= {32} 的随机串"
        )
    if not settings.NEO4J_PASSWORD:
        issues.append("NEO4J_PASSWORD 未配置：图谱相关接口会走降级/失败路径")
    if not settings.LLM_API_KEY or settings.LLM_API_KEY == "your-api-key-here":
        issues.append("LLM_API_KEY 未配置或仍是占位值：抽取与问答生成不可用")
    if not settings.EMBEDDING_API_KEY:
        issues.append("EMBEDDING_API_KEY 未配置：RAG 会静默退回关键词检索")
    return issues


@asynccontextmanager
async def lifespan(app: FastAPI):
    for issue in _audit_secrets():
        _logger.warning("启动自检：%s", issue)
    # 启动时初始化关系型数据库表结构（SQLite，幂等），并确保存在默认教师/管理员账号。
    # 两者都是「不存在才创建」，重复启动不会覆盖已有账号的密码或角色。
    #
    # 先自动备份、再迁移：init_tables() 里跑的是补列/回填/重建表这类**写操作**，
    # 一旦某次迁移出问题，用这次启动前的快照即可回到上一个可用状态。
    # 备份失败不阻塞启动（见 SQLDatabase.auto_backup 的取舍说明）。
    sql_db.auto_backup()
    # 建表/迁移与默认账号初始化是同步 SQLite DDL/DML，移出事件循环
    await asyncio.to_thread(sql_db.init_tables)
    await asyncio.to_thread(sql_db.ensure_default_teacher)
    await asyncio.to_thread(sql_db.ensure_default_admin)

    # 重启恢复：解析/抽取/建图都在进程内的 asyncio 任务里跑，进程重启后库里会残留
    # PARSING / EXTRACTING / BUILDING —— 没有任务在跑却一直显示「处理中」。这里收敛为
    # FAILED 并写明原因，教师才能看到「重试」。多 worker 部署请设 RECONCILE_ON_STARTUP=0。
    if settings.RECONCILE_ON_STARTUP:
        try:
            # 恢复扫描是同步 SQLite/调度操作，且可能排后台任务；移出事件循环
            await asyncio.to_thread(DocumentService.reconcile_interrupted)
        except Exception:  # noqa: BLE001 - 恢复失败不应阻止服务启动
            _logger.exception("启动恢复失败（不影响启动）")

    # 图谱索引/约束（幂等 IF NOT EXISTS）。此前 `init_schema()` 只定义、从未被调用——
    # 本机之所以有索引是历史手工建的，**全新部署不会建**：MERGE 会退化成 Label 扫描，
    # 批量建图与图谱读取都会慢一个量级，`kp_id` 唯一约束也缺失。
    # 图库不可用时只告警：不能让「没装 Neo4j」阻止整个服务启动（既有降级路径保留）。
    try:
        # Neo4j 同步驱动（建约束/索引是 DDL，可能秒级），移出事件循环
        if await asyncio.to_thread(db.init_schema):
            _logger.info("Neo4j 约束与索引初始化完成")
        else:
            _logger.warning("Neo4j 不可达，已跳过约束/索引初始化（服务仍可启动，图谱功能会降级）")
    except Exception as exc:  # noqa: BLE001
        _logger.warning("初始化 Neo4j 索引/约束失败（图谱功能可能变慢或降级）：%s", exc)

    # 定时备份（P0）：后台 asyncio 任务，首次执行在一个完整间隔之后（启动瞬间已有 auto_backup 快照）。
    # 多 worker 部署请只在一个进程开启，或关闭它改用外部定时任务。
    backup_task = None
    if settings.BACKUP_SCHEDULE_ENABLED:
        backup_task = asyncio.create_task(backup.scheduler_loop(_logger))
        _logger.info("定时备份已启用：每 %.2f 小时一次（保留最近 %s 份）",
                     settings.BACKUP_INTERVAL_HOURS, settings.AUTO_BACKUP_KEEP)

    try:
        yield
    finally:
        if backup_task is not None:
            backup_task.cancel()
            try:
                await backup_task
            except asyncio.CancelledError:
                pass
            except Exception:  # noqa: BLE001
                _logger.warning("停止定时备份任务时出错（不影响退出）", exc_info=True)
        # 驱动在 lifespan 里可能是惰性创建后才存在的；关闭失败不应阻止进程退出。
        try:
            db.close()
        except Exception:  # noqa: BLE001
            _logger.warning("关闭 Neo4j 驱动失败（不影响退出）", exc_info=True)


app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="基于AIGC的课程知识图谱智能构建与学习系统",
    lifespan=lifespan,
    # 接口文档默认开放（开发/答辩演示方便）；公网长期部署建议 DOCS_ENABLED=0，
    # 避免把全部接口形状公开给陌生人。关掉后 /docs、/redoc、/openapi.json 均 404。
    docs_url="/docs" if settings.DOCS_ENABLED else None,
    redoc_url="/redoc" if settings.DOCS_ENABLED else None,
    openapi_url="/openapi.json" if settings.DOCS_ENABLED else None,
)

# ---- 单端口对外部署：可选托管前端构建产物（说明见 docs/外网访问指南.md）----
# 默认关闭，行为与之前完全一致：开发时前端由 Vite(:5173) 提供、/api 反代到 8000。
# 需要「别人的电脑用浏览器直接访问」时（局域网 / 内网穿透 / 云服务器），设置
#   FRONTEND_DIST=<仓库>/frontend-vue/dist
# 前端与 API 由 8000 **同源**提供：只暴露一个端口、无需 CORS、也只需一条隧道，
# 且不会把 Vite 开发服务器（不适合公网）暴露出去。改前端后要重新 npm run build。
_FRONTEND_DIST: Path | None = None


def _resolve_frontend_dist() -> Path | None:
    raw = (os.getenv("FRONTEND_DIST") or "").strip()
    if not raw:
        return None
    path = Path(raw).expanduser()
    if not path.is_absolute():
        # 相对路径按 backend/ 解析（与 UPLOAD_DIR 等既有路径变量保持一致）
        path = Path(__file__).resolve().parents[1] / path
    path = path.resolve()
    if (path / "index.html").is_file():
        return path
    _logger.warning(
        "FRONTEND_DIST=%s 下缺少 index.html，前端静态托管未启用；"
        "请先在 frontend-vue 目录执行 npm run build（或 python start.py --public）",
        raw,
    )
    return None


_FRONTEND_DIST = _resolve_frontend_dist()
if _FRONTEND_DIST is not None:
    _logger.info("已启用前端静态托管：%s", _FRONTEND_DIST)


@app.middleware("http")
async def collect_request_metrics(request: Request, call_next):
    """采集请求指标 + 请求 ID + 慢请求/异常观测（供管理员端「系统监控」展示）。

    只做内存计数与环形缓冲，不写库：监控数据本身不应该成为新的故障点或性能负担。
    计数在响应返回后追加，异常路径也计入（errors），故 5xx 不会被漏掉。

    指标 key 使用路由模板（如 /api/v1/documents/{doc_id}）而不是原始 URL：
    否则每个文档 id / 用户 id 都会生成一个独立桶，长跑进程内存持续增长，
    管理端的「按路径统计」也会被大量一次性路径淹没。

    每个请求生成 `X-Request-ID`（回写响应头并进入日志/异常记录，便于按 id 串查）。
    超过 `SLOW_REQUEST_MS` 的请求打 warning 并进入慢请求缓冲；5xx 进入异常缓冲。
    """
    started = time.perf_counter()
    rid = observability.new_request_id()
    path = _metric_path(request)
    try:
        try:
            response = await call_next(request)
        except Exception as exc:
            duration_ms = (time.perf_counter() - started) * 1000
            metrics.record_request(path, 500, duration_ms)
            if not getattr(request.state, "error_recorded", False):
                observability.record_error(request.method, path, 500, duration_ms,
                                           error=repr(exc))
            raise
        duration_ms = (time.perf_counter() - started) * 1000
        status_code = response.status_code
        metrics.record_request(path, status_code, duration_ms)
        if status_code >= 500 and not getattr(request.state, "error_recorded", False):
            observability.record_error(request.method, path, status_code, duration_ms)
        if settings.SLOW_REQUEST_MS > 0 and duration_ms >= settings.SLOW_REQUEST_MS:
            observability.record_slow_request(request.method, path, status_code, duration_ms)
            _logger.warning("慢请求 %s %s status=%s 耗时 %.0f ms（阈值 %.0f ms）rid=%s",
                            request.method, path, status_code, duration_ms,
                            settings.SLOW_REQUEST_MS, rid)
        response.headers["X-Request-ID"] = rid
        return response
    finally:
        observability.clear_request_id()


def _metric_path(request: Request) -> str:
    """路由匹配成功时用模板路径，否则回退到原始 path（未匹配的 404 数量通常有限）。"""
    route = request.scope.get("route")
    return getattr(route, "path", None) or request.url.path


# CORS 配置：白名单来自 CORS_ORIGINS，生产环境不要使用 *。
# 前端使用 Authorization: Bearer（localStorage），不依赖 Cookie，故关闭 credentials。
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _error_response(status_code: int, code: int, message: str) -> JSONResponse:
    """统一错误响应形状：{code, message, detail, data, timestamp}。

    保留 detail 字段与 FastAPI 默认习惯兼容，前端拦截器会优先读 detail。
    """
    return JSONResponse(
        status_code=status_code,
        content={
            "code": code,
            "message": message,
            "detail": message,
            "data": None,
            "timestamp": datetime.now(timezone.utc).isoformat(),
        },
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    """把 FastAPI 默认的英文 422 数组转换成一条可读的中文错误。

    之前前端会把 detail 数组 JSON.stringify 后塞进 toast，用户看到的是
    [{"type":"missing","loc":["body","course_id"],...}] 这类内容。
    """
    errors = exc.errors() or []
    first = errors[0] if errors else {}
    loc = ".".join(str(x) for x in first.get("loc", []) if x != "body")
    msg = first.get("msg", "参数不合法")
    # 常见 Pydantic 英文错误转中文，避免把 "Field required" 这类文本直接给终端用户
    msg = {
        "Field required": "缺少必填字段",
        "Input should be a valid integer": "必须是整数",
        "Input should be a valid string": "必须是字符串",
        "Input should be a valid list": "必须是列表",
    }.get(msg, msg)
    field = f"「{loc}」" if loc else "请求体"
    return _error_response(422, 4001, f"参数校验失败：{field}{msg}")


@app.exception_handler(UsageLimitExceeded)
async def usage_limit_exception_handler(request: Request, exc: UsageLimitExceeded):
    return _error_response(429, 4029, str(exc))


@app.exception_handler(AIRequestError)
async def ai_request_exception_handler(request: Request, exc: AIRequestError):
    status = 429 if exc.kind == "rate_limit" else 503
    return _error_response(status, 5030, str(exc))


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    """兜底未捕获异常：记录完整堆栈到服务端日志/异常缓冲，对外只返回固定文案。"""
    _logger.exception("未捕获异常 %s %s", request.method, request.url.path)
    # 带上异常摘要进环形缓冲（中间件那边看到 error_recorded 就不再重复记一条）
    observability.record_error(request.method, _metric_path(request), 500, 0.0,
                               error=f"{type(exc).__name__}: {exc}")
    request.state.error_recorded = True
    return _error_response(500, 5000, "服务器内部错误，请稍后重试")

# 注册路由
app.include_router(auth.router)
app.include_router(auth.legacy_router)
app.include_router(courses.router)
app.include_router(knowledge_graph.router)
app.include_router(knowledge_graph.legacy_router)
app.include_router(qa.router)
app.include_router(learning_path.router)
app.include_router(learning.router)
app.include_router(graph.router)
app.include_router(documents.router)
app.include_router(dashboard.router)
app.include_router(favorites.router)
app.include_router(teacher.router)
# 课程中心：成员管理（复用 /api/v1/courses 前缀）、邀请、个人中心
app.include_router(course_members.router)
app.include_router(invites.router)
app.include_router(profile.router)
# 题库：教师手动出题 + 学生练习（合作者 PR #3）
app.include_router(questions.router)
app.include_router(practice.router)
app.include_router(study.router)
app.include_router(academic.router)
# 题库 Scope B：主观题（填空/解答）教师批改
app.include_router(grading.router)
# 管理员端：平台治理 / 用户管理 / 课程治理 / 资源管理 / 系统监控 / 审计日志
app.include_router(admin.router)
# 管理员端 · 文档级知识融合（候选扫描 / 审核 / 应用 / 撤销，全部按 document_id 隔离）
app.include_router(admin_fusion.router)


@app.get("/")
async def root():
    # 单端口对外部署时根路径直接给前端页面；未启用时保持原来的 JSON 问候。
    if _FRONTEND_DIST is not None:
        return FileResponse(_FRONTEND_DIST / "index.html",
                            headers={"Cache-Control": "no-cache"})
    return {
        "message": f"欢迎使用{settings.PROJECT_NAME}",
        "version": settings.VERSION
    }


@app.get("/health")
async def health_check():
    """存活检查（liveness）：只表示进程能响应，不查数据库。

    为什么不能在这里查 Neo4j：图库不可达时，驱动连接超时是 2 秒（IPv6/IPv4 各一次），
    单次请求会到 4 秒；前端健康检查只等 3 秒，会被误判为「服务不可用」。
    依赖状态请访问 /health/deps（readiness，允许慢）。
    """
    if getattr(app.state, "learning_demo", False):
        return {"status": "ok", "mode": "learning_demo"}
    return {"status": "ok"}


@app.get("/health/deps")
async def health_dependencies():
    """依赖检查（readiness）：关系库与 Neo4j 的真实连通状态、耗时与运维信息。

    运维/管理端使用；前端登录页不使用该接口，避免 Neo4j 故障拖慢登录页。
    `dependencies` 的关系库键随后端变化（`sqlite` / `mysql`），Neo4j 固定 `neo4j`；
    额外给出每项耗时、数据库后端与 schema 版本、上传/备份目录剩余空间，便于定位问题。
    """
    backend = "mysql" if dialect.is_mysql() else "sqlite"
    deps = {backend: "ok", "neo4j": "ok"}
    latency = {}
    started = time.perf_counter()
    try:
        await asyncio.to_thread(sql_db.ping)
    except Exception as exc:  # noqa: BLE001
        _logger.warning("健康检查：%s 不可用：%s", backend, exc)
        deps[backend] = "error"
    latency[f"{backend}_ms"] = round((time.perf_counter() - started) * 1000, 1)

    started = time.perf_counter()
    try:
        await asyncio.to_thread(db.query, "RETURN 1 AS ok")
    except Exception as exc:  # noqa: BLE001
        _logger.warning("健康检查：Neo4j 不可用：%s", exc)
        deps["neo4j"] = "error"
    latency["neo4j_ms"] = round((time.perf_counter() - started) * 1000, 1)

    database = {"backend": backend, "schema_revision": None}
    try:
        from .db import migrate as _migrate
        if deps[backend] == "ok":
            database["schema_revision"] = _migrate.current_revision(sql_db)
    except Exception as exc:  # noqa: BLE001 - 诊断信息取不到不影响整体健康判定
        _logger.warning("健康检查：读取数据库版本失败：%s", exc)

    def _disk(path: str):
        try:
            base = path if os.path.exists(path) else os.path.dirname(path)
            usage = shutil.disk_usage(base)
            return {"path": path, "free_gb": round(usage.free / 1024 ** 3, 2),
                    "total_gb": round(usage.total / 1024 ** 3, 2)}
        except OSError:
            return None

    return {
        "status": "ok" if all(v == "ok" for v in deps.values()) else "degraded",
        "version": settings.VERSION,
        "dependencies": deps,
        "latency_ms": latency,
        "database": database,
        "disk": {"uploads": _disk(settings.UPLOAD_DIR), "backups": _disk(settings.BACKUP_DIR)},
    }


# ---- 前端静态资源与 SPA 回退（仅在设置了 FRONTEND_DIST 时注册）----
# 注册顺序很重要：必须放在所有 API、/health、/docs 路由之后。Starlette 按注册顺序
# 匹配，兜底路由放最后才不会吞掉上面的接口。
if _FRONTEND_DIST is not None:
    # Windows 注册表把 .mjs 记为 text/plain，而 Starlette 的 StaticFiles 直接沿用
    # mimetypes 的探测结果。PDF.js 的 worker 是 .mjs，浏览器对 module worker 做
    # 严格 MIME 校验，text/plain 会被拒绝执行 → 对外模式下（后端托管 dist）PDF
    # 一律打不开（"Setting up fake worker failed"）。开发模式由 Vite 提供资源，
    # 所以只在 --public / 内网穿透部署时暴露。先 init() 再 add_type：反过来会被
    # 一次惰性 init 读取注册表后的值覆盖回去。
    mimetypes.init()
    mimetypes.add_type("text/javascript", ".mjs")

    _assets_dir = _FRONTEND_DIST / "assets"
    if _assets_dir.is_dir():
        # Vite 产物文件名带内容哈希，可放心长缓存
        app.mount("/assets", StaticFiles(directory=str(_assets_dir)),
                  name="frontend-assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def serve_frontend(full_path: str):
        """前端静态文件 + Vue Router（history 模式）的 SPA 回退。

        `/api`、`/health`、`/docs` 前缀未命中具体路由时必须返回 404，不能回退成
        index.html——否则前端 axios 会把 HTML 当 JSON 解析，报错完全无法定位。
        """
        if (full_path == "health" or full_path.startswith("health/")
                or full_path.startswith(("api/", "docs", "redoc", "openapi.json"))):
            raise HTTPException(status_code=404, detail="Not Found")
        # 目录穿越防护：解析后必须仍位于 dist 内（如 /../../backend/.env）
        target = (_FRONTEND_DIST / full_path).resolve()
        if full_path and target.is_file() and target.is_relative_to(_FRONTEND_DIST):
            return FileResponse(target)
        # history 模式：/login、/courses/1 刷新时磁盘上无对应文件，交给前端路由接管
        return FileResponse(_FRONTEND_DIST / "index.html",
                            headers={"Cache-Control": "no-cache"})


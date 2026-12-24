"""
文档上传与处理服务（对齐规划文档 6.2.1 上传文档接口 + 3.2.1 知识抽取数据流）

流程：校验课程归属(整数 course_id) -> 存文件 -> 建文档记录 -> 解析 -> 抽取 -> 入图 -> 回填状态
"""
import asyncio
import logging
import os
import hashlib
from datetime import datetime

from ..core import cache
from ..core.config import settings
from ..core.database import db
from ..core.permissions import Permissions
from ..core.sql_database import sql_db
from ..core.storage import document_relative_path, resolve_document_path
from ..core.usage import track_usage
from .knowledge_extractor import KnowledgeExtractor
from .kg_manager import KnowledgeGraphManager
from . import task_state
from . import extraction_diagnostics as extraction_diag

_logger = logging.getLogger(__name__)

# 批量上传的后台处理并发上限。
# 知识抽取是 LLM 外部调用，同时跑太多文档会触发供应商限流；同时前端批量上传不再
# 等请求返回，必须由后端控制并发。取 2：单文档内 KnowledgeExtractor 自己还会分块
# 并发（_MAX_CONCURRENCY），两者相乘仍处于可控范围。
_PROCESS_CONCURRENCY = 2

# 后台任务的 semaphore / 强引用。进程内状态；「正在处理」注册表走
# cache.RunningRegistry（Redis 可用时跨进程共享，否则退回进程内集合）。
_semaphore_state = {"loop": None, "sem": None}
_background_tasks = set()
_registry = cache.RunningRegistry()

# 注册表心跳间隔（秒）：任务在跑时定期刷新，进程被杀后心跳停止、
# 注册表条目在 RunningRegistry._STALE_SECONDS 后自动失效（文档可重试/被恢复收敛）。
_HEARTBEAT_INTERVAL = 15

_arq_pool_state = {"loop": None, "pool": None}


def _get_semaphore() -> asyncio.Semaphore:
    """按当前事件循环惰性创建 semaphore（测试里 asyncio.run 会换循环）。"""
    loop = asyncio.get_running_loop()
    if _semaphore_state["sem"] is None or _semaphore_state["loop"] is not loop:
        _semaphore_state["sem"] = asyncio.Semaphore(_PROCESS_CONCURRENCY)
        _semaphore_state["loop"] = loop
    return _semaphore_state["sem"]


def _parse_file_sync(path: str) -> str:
    """在线程中执行文档解析（统一走 DocumentParser.parse_threaded 的底层入口）。"""
    from .document_parser import _parse_blocking
    return _parse_blocking(path)


def _write_file_sync(path: str, content: bytes) -> None:
    with open(path, "wb") as f:
        f.write(content)


# 扩展名 -> 文档类型（对齐规划文档表格 10 的 file_type ENUM）
EXT_TO_FILE_TYPE = {".pdf": "PDF", ".txt": "TXT", ".docx": "DOCX", ".md": "MD"}

# 文档类型 -> HTTP Content-Type（供在线阅读接口使用；不声明 charset：
# TXT/MD 的真实编码由前端读取字节后自行探测，避免后端声明一个可能错误的具体编码）
FILE_TYPE_TO_MEDIA_TYPE = {
    "PDF": "application/pdf",
    "TXT": "text/plain",
    "MD": "text/markdown",
    "DOCX": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
}


def _media_type_for(file_type: str) -> str:
    """文件类型 -> Content-Type；未知类型退化为二进制流"""
    return FILE_TYPE_TO_MEDIA_TYPE.get(file_type, "application/octet-stream")


def _clean_filename(filename: str) -> str:
    """清洗文件名：仅保留 basename，防止路径穿越攻击（对齐规划文档 6.2.1 校验规则）"""
    return os.path.basename(filename.replace("\\", "/"))


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _doc_payload(doc: dict) -> dict:
    """把 t_document 行映射为对外文档结构（不含 file_path/file_sha256 等内部字段）"""
    return {
        "doc_id": doc["doc_id"],
        "course_id": doc["course_id"],
        "file_name": doc["file_name"],
        "file_type": doc["file_type"],
        "file_size": doc["file_size"],
        "parse_status": doc["parse_status"],
        "extract_status": doc["extract_status"],
        # 图谱入库阶段：批量上传下「上传成功」≠「图谱构建成功」，
        # 前端只有看到 graph_status=COMPLETED 才标记该文件处理成功。
        "graph_status": doc.get("graph_status") or "PENDING",
        # 失败原因：教师定位问题的唯一线索，按文档返回
        "error_message": doc.get("error_message"),
        "entity_count": doc["entity_count"],
        "relation_count": doc["relation_count"],
        "vector_collection": doc.get("vector_collection"),
        "created_at": doc["created_at"],
        "updated_at": doc.get("updated_at"),
    }


class DocumentService:
    """文档上传与知识图谱构建服务"""

    # ---------- 上传校验 / 落盘（单文件与批量共用） ----------

    @staticmethod
    def _validate_upload(content: bytes, filename: str) -> dict:
        """校验格式 / 空文件 / 大小，返回 {ok, file_name, file_type} 或错误结构。"""
        filename = _clean_filename(filename)
        ext = os.path.splitext(filename)[1].lower()
        if ext not in EXT_TO_FILE_TYPE:
            return {"ok": False, "code": 1001, "file_name": filename,
                    "message": f"文件格式不支持，仅支持 PDF/TXT/DOCX/MD，收到: {ext or '无扩展名'}"}
        if not content:
            return {"ok": False, "code": 1003, "file_name": filename, "message": "文件为空"}
        if len(content) > settings.MAX_UPLOAD_SIZE:
            return {"ok": False, "code": 1002, "file_name": filename,
                    "message": f"文件大小超限，最大 {settings.MAX_UPLOAD_SIZE // 1024 // 1024}MB"}
        return {"ok": True, "file_name": filename, "file_type": EXT_TO_FILE_TYPE[ext]}

    @staticmethod
    def _find_reusable_duplicate(course_id: int, digest: str) -> dict:
        """同课程内可复用的同内容文档；没有则返回 None。

        两个必须排除的情形：
        - 文档已判失败（parse/extract/graph FAILED）：教师重传同一文件是**修复**，
          不能被一条历史失败记录挡回去；
        - 记录还在、源文件已丢失：复用它的结果是「上传成功但永远处理不了」，
          不如按新上传落一份完整文件。
        """
        existing = sql_db.get_document_by_sha256(course_id, digest, usable_only=True)
        if not existing:
            return None
        path = resolve_document_path(existing)
        if not path or not os.path.exists(path):
            return None
        return existing

    @staticmethod
    async def _persist_document(course_id: int, teacher_id: int, filename: str,
                                file_type: str, content: bytes) -> dict:
        """建文档记录 + 落盘，返回 {ok, document_id, file_sha256}。

        每个文件都拿到自己的 doc_id，后续解析/抽取/入图全部以它为作用域——
        批量上传绝不把多个文档合并成一张图。
        """
        digest = _sha256(content)
        doc_id = sql_db.create_document(
            course_id=course_id, uploader_id=teacher_id,
            file_name=filename, file_type=file_type, file_size=len(content),
            file_sha256=digest,
        )
        save_dir = os.path.join(settings.UPLOAD_DIR, str(course_id))
        save_path = os.path.join(save_dir, f"{doc_id}_{filename}")
        try:
            os.makedirs(save_dir, exist_ok=True)
            await asyncio.to_thread(_write_file_sync, save_path, content)
        except OSError as e:
            # 落盘失败时不要留下一条没有文件的空记录（列表里会永远停在 UPLOADED）
            try:
                sql_db.delete_document(doc_id)
            except Exception:
                pass
            return {"ok": False, "code": 5001, "message": f"文件存储失败: {str(e)}"}
        # 库里存**相对 UPLOAD_DIR 的路径**（换机器/恢复备份后仍能解析），
        # save_path 只用于本次落盘。历史行的绝对路径由 resolve_document_path 兼容。
        sql_db.update_document(
            doc_id, file_path=document_relative_path(course_id, doc_id, filename))
        return {"ok": True, "document_id": doc_id, "file_sha256": digest}

    @staticmethod
    def _success_payload(doc: dict, status: str = "completed") -> dict:
        """上传接口返回结构（保持单文件上传的既有字段）。"""
        return {
            "document_id": doc["doc_id"],
            "course_id": doc["course_id"],
            "filename": doc["file_name"],
            "status": status,
            "parse_status": doc["parse_status"],
            "extract_status": doc["extract_status"],
            "graph_status": doc.get("graph_status") or "PENDING",
            "entity_count": doc["entity_count"],
            "relation_count": doc["relation_count"],
            "created_at": doc["created_at"],
        }

    # ---------- 单文档处理（同步单传与后台批量共用） ----------

    @staticmethod
    async def _process_document(doc_id: int, resume: bool = False) -> dict:
        """对**一个** document_id 完成 解析 → 抽取 → 入图，逐步写真实状态。

        任何一步失败都立即落库并返回，不静默当成成功；调用方（后台任务）据此
        让失败文件独立结束，不影响其他文档。

        `resume=True`（仅启动恢复使用）：解析文本 / 抽取结果若已作为中间产物落盘
        （且 sha256 与当前文件一致），直接复用，跳过昂贵的解析或 LLM 调用。
        教师显式重试**不走**复用（`retry_document` 会先清产物），保证「重试 = 重来」。
        """
        doc = sql_db.get_document(doc_id)
        if doc is None:
            return {"ok": False, "code": 2002, "message": f"文档不存在: doc_id={doc_id}"}
        course_id = doc["course_id"]
        sha = doc.get("file_sha256")

        path = resolve_document_path(doc)
        if not path or not os.path.exists(path):
            message = "文档文件不存在或已被移除，无法处理"
            sql_db.update_document(doc_id, parse_status="FAILED", error_message=message)
            return {"ok": False, "code": 2003, "message": message}

        # 任务行的 attempts 在这里 +1：每进入一次 _process_document 就是一次新尝试
        DocumentService._task_stage(doc_id, course_id, "PARSE", bump_attempts=True)

        # 1. 解析（UPLOADED -> PARSING -> PARSED/FAILED）；有产物则跳过
        text = task_state.load_parsed(doc_id, sha) if resume else None
        if text:
            _logger.info("断点续跑：复用解析产物 doc_id=%s（省掉重新解析）", doc_id)
            sql_db.update_document(doc_id, parse_status="PARSED", error_message=None)
        else:
            sql_db.update_document(doc_id, parse_status="PARSING", error_message=None)
            try:
                text = await asyncio.to_thread(_parse_file_sync, path)
            except Exception as e:
                message = f"解析失败: {str(e)}"
                sql_db.update_document(doc_id, parse_status="FAILED", error_message=message)
                DocumentService._task_failed(doc_id, course_id, "PARSE", message)
                return {"ok": False, "code": 2005, "message": f"文档解析失败: {str(e)}"}

            # 解析结果为空（如扫描版 PDF 无文本层）时提前报错，避免静默产出 0 知识点
            if not text or not text.strip():
                message = "解析结果为空（可能是扫描版 PDF 无文本层，无法抽取知识）"
                sql_db.update_document(doc_id, parse_status="FAILED", error_message=message)
                DocumentService._task_failed(doc_id, course_id, "PARSE", message)
                return {"ok": False, "code": 2005, "message": message}
            task_state.save_parsed(doc_id, sha, text)
            sql_db.update_document(doc_id, parse_status="PARSED")

        # 解析期间文档可能已被删除（多进程部署、或管理员从另一实例清理）。
        # 此时不再继续抽取，避免白花一次 LLM 调用。
        if not DocumentService._scope_exists(doc_id, course_id):
            _logger.warning("文档在处理期间被删除，终止任务 doc_id=%s", doc_id)
            return {"ok": False, "code": 4009, "message": "文档已被删除，任务终止"}

        # 2. 抽取（PENDING -> EXTRACTING -> COMPLETED/FAILED）；有产物则跳过（省一次 LLM 调用）
        DocumentService._task_stage(doc_id, course_id, "EXTRACT")
        partial_message = None
        cached = task_state.load_extraction(doc_id, sha) if resume else None
        if cached:
            entities = cached["entities"]
            relations = cached["relations"]
            _logger.info("断点续跑：复用抽取产物 doc_id=%s（%s 实体 / %s 关系，未调用 LLM）",
                         doc_id, len(entities), len(relations))
            sql_db.update_document(doc_id, extract_status="COMPLETED", error_message=None)
        else:
            sql_db.update_document(doc_id, extract_status="EXTRACTING", error_message=None)
            try:
                # 记账上下文：缓存命中不会产生真实请求，也就不会写 usage 行
                with track_usage("extraction", user_id=doc.get("uploader_id"),
                                 course_id=course_id, document_id=doc_id,
                                 source="background"):
                    result = await KnowledgeExtractor().extract(text)
            except Exception as e:
                message = f"抽取失败: {str(e)}"
                sql_db.update_document(doc_id, extract_status="FAILED", error_message=message)
                DocumentService._task_failed(doc_id, course_id, "EXTRACT", message)
                return {"ok": False, "code": 3003, "message": f"知识抽取失败: {str(e)}"}

            # 抽取结果带 error（至少一个分块失败）时分两种情况：
            # - 有分块成功（succeeded_chunk_count > 0）：**保留可用结果继续入库**。
            #   长文档按块并发抽取，个别块超时/限流很常见；旧实现让一个块失败就整篇
            #   作废，教师必须整篇重传，既浪费已成功的 LLM 调用，也丢了可用知识点。
            #   失败信息写进 error_message 作为「部分完成」提示，不冒充完全成功。
            # - 全部分块失败（或旧结构没有计数）：维持整篇失败。
            succeeded_chunks = result.get("succeeded_chunk_count")
            if result.get("error"):
                if not succeeded_chunks:
                    message = str(result["error"])
                    sql_db.update_document(doc_id, extract_status="FAILED", error_message=message)
                    DocumentService._task_failed(doc_id, course_id, "EXTRACT", message)
                    return {"ok": False, "code": 3003, "message": f"知识抽取失败: {message}"}
                partial_message = (
                    f"部分分块抽取失败（成功 {succeeded_chunks}/{result.get('chunk_count', '?')}）："
                    f"{result['error']}")
                _logger.warning("文档 %s 部分分块抽取失败，已保留成功部分: %s",
                                doc_id, partial_message)

            entities = result.get("entities", [])
            relations = result.get("relations", [])
            # 抽取成功后立刻落盘：这是最贵的一步，任何后续失败（建图/重启）都不应重花钱
            task_state.save_extraction(doc_id, sha, entities, relations)

        # v1.4：抽取诊断只写日志，不落核心表、不改 API/前端 schema。
        # 新抽取直接复用 _merge_results 的汇总；断点续跑复用旧产物时现场补算，
        # 让「复用产物」与「重新抽取」在日志里都有同样的质量信号。
        diagnostics_payload = result.get("diagnostics") if not cached else None
        if not isinstance(diagnostics_payload, dict):
            diagnostics_payload = extraction_diag.build_diagnostics(
                {"entities": entities, "relations": relations}, text)
        diagnostics_summary = extraction_diag.summarize_diagnostics(diagnostics_payload)
        _logger.info(
            "抽取诊断 doc_id=%s 实体证据=%s 关系证据=%s direction_basis=%s 未匹配提及=%d",
            doc_id,
            diagnostics_summary["entities"]["evidence"],
            diagnostics_summary["relations"]["evidence"],
            diagnostics_summary["relations"]["direction_basis"],
            diagnostics_summary["unmatched_mentions"]["total"],
        )

        # 3. 入图（整数 course_id + 文档级 document_id；每个文档独立建图）
        # 入图前必须再确认作用域仍存在：删除与后台任务并发时，绝不能向已删除的
        # (course_id, document_id) 写入节点——文档行一旦消失，就再也没有入口能清理它们。
        if not DocumentService._scope_exists(doc_id, course_id):
            _logger.warning("文档在入图前被删除，终止任务 doc_id=%s", doc_id)
            return {"ok": False, "code": 4009, "message": "文档已被删除，任务终止"}

        sql_db.update_document(
            doc_id,
            extract_status="COMPLETED",
            entity_count=len(entities),
            relation_count=len(relations),
            graph_status="BUILDING",
            # 部分分块失败时保留提示；完全成功时清空历史错误
            error_message=partial_message,
        )
        DocumentService._task_stage(doc_id, course_id, "BUILD")
        try:
            await asyncio.to_thread(
                KnowledgeGraphManager.build_graph, course_id, doc_id, entities, relations)
        except Exception as e:
            message = f"图谱构建失败: {str(e)}"
            # 失败时作用域若已消失，建图中途落下的部分节点也要清掉
            if not DocumentService._scope_exists(doc_id, course_id):
                DocumentService._cleanup_deleted_scope(course_id, doc_id)
                return {"ok": False, "code": 4009, "message": "文档已被删除，任务终止"}
            sql_db.update_document(doc_id, graph_status="FAILED", error_message=message)
            # 建图失败**保留**抽取产物：重跑建图不该再花一次 LLM 的钱
            DocumentService._task_failed(doc_id, course_id, "BUILD", message)
            return {"ok": False, "code": 5002, "message": message}

        # 入图完成后兜底：若删除发生在构建过程中，把本次写入的节点/关系清掉
        if not DocumentService._scope_exists(doc_id, course_id):
            _logger.warning("文档在入图期间被删除，清理残留图谱 doc_id=%s", doc_id)
            DocumentService._cleanup_deleted_scope(course_id, doc_id)
            return {"ok": False, "code": 4009, "message": "文档已被删除，任务终止"}

        # 4. 只有图谱真正入库后才标记完成（此时才清中间产物：留着只会占空间）。
        # error_message 保留部分分块失败的提示：状态是 COMPLETED，但教师仍应看到
        # 这篇文档的知识抽取并不完整，必要时可重试。
        sql_db.update_document(doc_id, graph_status="COMPLETED", error_message=partial_message)
        task_state.clear(doc_id)
        DocumentService._task_done(doc_id, course_id)

        return {"ok": True, "code": 0, "message": "success",
                "data": DocumentService._success_payload(sql_db.get_document(doc_id))}

    @staticmethod
    def _stamp() -> str:
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    @staticmethod
    def _task_stage(doc_id: int, course_id: int, stage: str, *,
                    bump_attempts: bool = False) -> None:
        """记录任务进入某阶段 + 刷新心跳 + 回写当前可复用的中间产物。

        全部包在 try 里：任务状态是「可观测性」，写它失败绝不能拖垮真正的流水线。
        """
        try:
            sha = (sql_db.get_document(doc_id) or {}).get("file_sha256")
            artifacts = task_state.available(doc_id, sha)
            sql_db.upsert_document_task(
                doc_id, course_id,
                bump_attempts=bump_attempts,
                stage=stage,
                status="RUNNING",
                error_message=None,
                heartbeat_at=DocumentService._stamp(),
                artifacts=",".join(artifacts) or None,
            )
        except Exception:  # noqa: BLE001
            _logger.warning("任务状态写入失败 doc_id=%s stage=%s", doc_id, stage, exc_info=True)

    @staticmethod
    def _task_failed(doc_id: int, course_id: int, stage: str, message: str) -> None:
        try:
            sql_db.upsert_document_task(
                doc_id, course_id, stage=stage, status="FAILED",
                error_message=message, heartbeat_at=DocumentService._stamp())
        except Exception:  # noqa: BLE001
            _logger.warning("任务失败状态写入失败 doc_id=%s", doc_id, exc_info=True)

    @staticmethod
    def _task_done(doc_id: int, course_id: int) -> None:
        try:
            sql_db.upsert_document_task(
                doc_id, course_id, stage="DONE", status="DONE",
                artifacts=None, error_message=None,
                heartbeat_at=DocumentService._stamp())
        except Exception:  # noqa: BLE001
            _logger.warning("任务完成状态写入失败 doc_id=%s", doc_id, exc_info=True)

    @staticmethod
    async def _run_document_task(doc_id: int, resume: bool = False) -> None:
        """后台任务的统一入口：受并发 semaphore 约束，异常兜底落库。"""
        stop_heartbeat = None
        heartbeat_task = None
        if cache.redis_enabled():
            # Redis 模式下注册表靠心跳维持「活着」；进程死掉心跳即停，
            # 条目自动失效（详见 cache.RunningRegistry 的说明）
            stop_heartbeat = asyncio.Event()
            heartbeat_task = asyncio.create_task(
                DocumentService._heartbeat_loop(doc_id, stop_heartbeat))
        try:
            async with _get_semaphore():
                await DocumentService._process_document(doc_id, resume=resume)
        except Exception as e:
            # 走到这里说明状态更新本身也失败了，尽最大努力留下失败原因
            _logger.exception("文档处理异常 doc_id=%s", doc_id)
            try:
                sql_db.update_document(
                    doc_id, graph_status="FAILED", error_message=f"处理异常: {str(e)}")
                doc = sql_db.get_document(doc_id) or {}
                DocumentService._task_failed(
                    doc_id, int(doc.get("course_id") or 0), "BUILD", f"处理异常: {str(e)}")
            except Exception:
                pass
        finally:
            if stop_heartbeat is not None:
                stop_heartbeat.set()
            if heartbeat_task is not None:
                heartbeat_task.cancel()
            _registry.discard(doc_id)

    @staticmethod
    async def _heartbeat_loop(doc_id: int, stop: asyncio.Event) -> None:
        """每 _HEARTBEAT_INTERVAL 秒刷新一次注册表心跳，直到任务结束。"""
        while not stop.is_set():
            _registry.heartbeat(doc_id)
            try:
                await asyncio.wait_for(stop.wait(), timeout=_HEARTBEAT_INTERVAL)
            except asyncio.TimeoutError:
                continue

    @staticmethod
    async def _get_arq_pool():
        """按当前事件循环惰性创建 arq 连接池（池绑定创建时的 loop）。"""
        loop = asyncio.get_running_loop()
        if _arq_pool_state["pool"] is None or _arq_pool_state["loop"] is not loop:
            from arq.connections import create_pool
            _arq_pool_state["pool"] = await create_pool(cache.arq_redis_settings())
            _arq_pool_state["loop"] = loop
        return _arq_pool_state["pool"]

    @staticmethod
    async def _schedule_processing(doc_id: int, resume: bool = False) -> bool:
        """把文档交给后台处理。同一文档重复调度返回 False。

        TASK_QUEUE=local（默认）：本进程 asyncio 后台任务；
        TASK_QUEUE=arq：入队到 ARQ（独立 worker 进程执行，见 app/worker.py），
        多副本部署下任务不随 Web 进程重启丢失。
        """
        if doc_id in _registry.active_ids():
            return False
        _registry.add(doc_id)
        if settings.TASK_QUEUE == "arq":
            try:
                pool = await DocumentService._get_arq_pool()
                await pool.enqueue_job("process_document", doc_id, resume=bool(resume))
                return True
            except Exception:  # noqa: BLE001 - 入队失败退回标失败由调用方处理
                _logger.exception("ARQ 入队失败 doc_id=%s", doc_id)
                _registry.discard(doc_id)
                return False
        try:
            task = asyncio.create_task(
                DocumentService._run_document_task(doc_id, resume=resume))
        except Exception:
            _registry.discard(doc_id)
            return False
        # 持有强引用，避免任务在完成前被 GC 回收
        _background_tasks.add(task)
        task.add_done_callback(_background_tasks.discard)
        return True

    @staticmethod
    def _schedule_from_sync(doc_id: int, resume: bool = False) -> bool:
        """从**同步**上下文（启动恢复线程）调度：自建一次性事件循环跑完入队。

        async 调用方请直接 `await _schedule_processing(...)`。
        """
        return asyncio.run(DocumentService._schedule_processing(doc_id, resume=resume))

    @staticmethod
    def _scope_exists(doc_id: int, course_id: int) -> bool:
        """文档与其所属课程是否仍然存在（后台任务的写入前置条件）。"""
        return (sql_db.get_document(int(doc_id)) is not None
                and sql_db.get_course(int(course_id)) is not None)

    @staticmethod
    def _cleanup_deleted_scope(course_id: int, doc_id: int) -> None:
        """清理已删除作用域的残留图谱；失败只记日志，任务本身已经终止。"""
        try:
            db.delete_document_graph(int(course_id), int(doc_id))
        except Exception:
            _logger.exception("清理已删除文档的残留图谱失败 course_id=%s doc_id=%s",
                              course_id, doc_id)

    @staticmethod
    def has_running_documents(course_id: int) -> bool:
        """该课程内是否有文档正在处理（删除课程前的检查）。

        Redis 模式下注册表跨进程共享，别的实例在跑也能看到（见 cache.RunningRegistry）。
        """
        docs = sql_db.list_documents_by_course(int(course_id))
        active = _registry.active_ids()
        return any(int(d["doc_id"]) in active for d in docs)

    # ---------- 启动恢复（阶段 4） ----------

    @staticmethod
    def reconcile_interrupted(reason: str = "服务重启导致任务中断，可点击重试") -> dict:
        """处理「上一进程遗留的中间态」，返回 `{scanned, recovered, resumed}`。

        为什么必须做：解析/抽取/建图都在后台任务里跑（local 模式在 Web 进程内，
        arq 模式在 worker 进程内），状态却只写进了 SQLite。进程一旦重启（或崩溃），
        库里会永久停在 `PARSING` / `EXTRACTING` / `BUILDING`——前端一直显示
        「处理中」，而实际上没有任何任务在跑。

        两种收敛方式（阶段 4 起）：

        | 条件 | 处理 | 代价 |
        |---|---|---|
        | 中间产物可复用（`parsed.txt` / `extracted.json` 且 sha256 一致） | **续跑**：保持状态，重新排后台任务，`resume=True` 跳过已完成的贵阶段 | 只花没做完的那一步 |
        | 无产物 / `RESUME_ON_STARTUP=0` / 调度失败 | 收敛为 **FAILED**，教师手动重试 | 从头再来 |

        自动续跑是安全的：产物带 sha256 指纹，文件被换掉就不会被误用；
        而「无产物还自动重跑」恰恰是不该做的（启动瞬间对全部积压文档发起 LLM 调用，
        费用与并发都不可控），所以那种情况保持旧的 FAILED 行为。

        只改**中间态**字段，已完成的阶段不回退。

        多副本部署（Redis 协作层启用时）的两道保护：
        1. **共享注册表**：本方法跳过「注册表里仍有活跃心跳」的文档——别的实例
           正在处理的文档绝不会被本实例误标 FAILED（这是旧实现的多副本 bug）；
        2. **分布式锁**：只有抢到锁的那个实例执行本扫描，避免多实例同时收敛。
        Redis 不可用时两道都退回单进程语义（行为与旧实现一致）。
        """
        if not cache.acquire_once_lock("reconcile", ttl_seconds=300):
            _logger.info("启动恢复：另一实例正在执行收敛扫描，本实例跳过")
            return {"scanned": 0, "recovered": 0, "resumed": 0, "skipped": "lock"}

        rows = sql_db._query(
            "SELECT doc_id, course_id, parse_status, extract_status, graph_status "
            "FROM t_document "
            "WHERE parse_status = 'PARSING' OR extract_status = 'EXTRACTING' "
            "   OR graph_status = 'BUILDING'"
        ) or []

        active = _registry.active_ids()
        recovered = 0
        resumed = 0
        for row in rows:
            did = int(row["doc_id"])
            # 正在处理（本进程 / Redis 模式下其他进程）的文档绝不能动
            if did in active:
                continue

            doc = sql_db.get_document(did) or {}
            sha = doc.get("file_sha256")
            artifacts = task_state.available(did, sha) if settings.RESUME_ON_STARTUP else []
            if artifacts:
                try:
                    if DocumentService._schedule_from_sync(did, resume=True):
                        resumed += 1
                        _logger.warning(
                            "启动续跑：doc_id=%s 复用中间产物 %s，从断点继续", did, artifacts)
                        continue
                except Exception:  # noqa: BLE001 - 续跑失败就退回标失败
                    _logger.exception("启动续跑调度失败 doc_id=%s", did)

            fields = {"error_message": reason}
            if row.get("parse_status") == "PARSING":
                fields["parse_status"] = "FAILED"
            if row.get("extract_status") == "EXTRACTING":
                fields["extract_status"] = "FAILED"
            if row.get("graph_status") == "BUILDING":
                fields["graph_status"] = "FAILED"
            try:
                sql_db.update_document(did, **fields)
                DocumentService._task_failed(did, int(row["course_id"]), "PARSE", reason)
                recovered += 1
            except Exception:  # noqa: BLE001 - 单条失败不应拖垮启动
                _logger.exception("启动恢复失败 doc_id=%s", did)

        if recovered:
            _logger.warning(
                "启动恢复：%s 篇文档残留中间状态且无可复用产物，已标记 FAILED 待重试", recovered)
        if resumed:
            _logger.warning("启动恢复：%s 篇文档已按断点续跑重新入队", resumed)
        return {"scanned": len(rows), "recovered": recovered, "resumed": resumed}

    # ---------- 单文件上传（保持原有同步语义） ----------

    @staticmethod
    async def process_upload(content: bytes, filename: str, course_id: int,
                             teacher_id: int = None, background: bool = False) -> dict:
        """
        处理文档上传全流程（上传到已存在课程；不再自动建课）。

        返回 {"ok": bool, "code": int, "message": str, "data": dict}
        - ok=True：data 含 document_id/course_id/filename/status/counts
        - ok=False：code/message 为业务错误码与描述（错误码见规划文档 6.2.1，2005 为解析失败扩展码）

        两种模式（阶段 4 起）：
        - `background=False`（默认，保持既有语义）：请求返回时图谱已构建完成；
        - `background=True`：落库后立即返回 `status=processing`，解析/抽取/建图交给后台任务
          （与批量上传共用 `_schedule_processing`，受同一并发上限约束）。
          大文件（几十页 PDF）同步跑完要几十秒到几分钟，会把一个请求一直占住；
          需要「点了就能离开」的调用方用这个模式，前端轮询文档列表即可。
        """
        # 1. 格式 / 大小校验
        checked = DocumentService._validate_upload(content, filename)
        if not checked["ok"]:
            return checked

        # 2. 教师（由 JWT 注入，缺省即报错；显式传入但不存在则报错）
        if teacher_id is None:
            return {"ok": False, "code": 1004, "message": "缺少教师信息"}
        elif sql_db.get_user_by_id(teacher_id) is None:
            return {"ok": False, "code": 1004, "message": f"教师账号不存在: user_id={teacher_id}"}

        # 3. 校验课程存在且归属当前教师（课程创建者或被邀请的协作教师）
        perm = Permissions.require_course_manage(
            course_id, {"user_id": teacher_id, "role": "teacher"})
        if not perm["ok"]:
            return {"ok": False, "code": perm["code"], "message": perm["message"]}

        # 4. 同课程内容去重（与批量上传同一口径）：重复提交同一份文件时复用原文档，
        # 不再重复解析 / 抽取 / 建图（一次抽取是真实 LLM 费用），并明确告知用户
        # 「文件已存在，请勿重复上传」。失败文档与源文件已丢失的文档不参与去重，
        # 见 _find_reusable_duplicate（usable_only=True 保证失败后可以重新上传）。
        digest = _sha256(content)
        existing = DocumentService._find_reusable_duplicate(course_id, digest)
        if existing:
            payload = DocumentService._success_payload(existing, status="existing")
            payload["duplicate"] = True
            return {"ok": True, "code": 0, "message": "文件已存在，请勿重复上传",
                    "data": payload}

        # 5. 建记录 + 落盘
        persisted = await DocumentService._persist_document(
            course_id, teacher_id, checked["file_name"], checked["file_type"], content)
        if not persisted["ok"]:
            return persisted

        # 6. 处理：同步（默认）或交给后台任务
        doc_id = persisted["document_id"]
        if background:
            # 异步模式：落库后立即返回，与批量上传共用同一条后台任务入口
            # （并发上限、状态写入、异常兜底都在 _run_document_task 里）。
            if not await DocumentService._schedule_processing(doc_id):
                return {"ok": False, "code": 4009, "message": "该文档正在处理中，请勿重复提交"}
            payload = DocumentService._success_payload(
                sql_db.get_document(doc_id), status="processing")
            payload["background"] = True
            return {"ok": True, "code": 0, "message": "已接收，正在后台处理", "data": payload}

        # 同步处理（与批量共用同一套状态写入，图谱完成才返回成功）
        if doc_id in _registry.active_ids():
            return {"ok": False, "code": 4009, "message": "该文档正在处理中，请勿重复提交"}
        _registry.add(doc_id)
        try:
            async with _get_semaphore():
                return await DocumentService._process_document(doc_id)
        finally:
            _registry.discard(doc_id)

    # ---------- 批量上传（快速落库 + 后台限流处理） ----------

    @staticmethod
    async def process_batch(files, course_id: int, teacher_id: int) -> dict:
        """批量上传：校验/落库/去重后立即返回，解析与建图在后台按并发上限执行。

        files 为 FastAPI 的 UploadFile 列表。每个文件独立返回 accepted / duplicate /
        failed 结果；单个文件校验失败不影响其他文件。
        """
        if not files:
            return {"ok": False, "code": 1001, "message": "未选择任何文件"}

        if teacher_id is None or sql_db.get_user_by_id(teacher_id) is None:
            return {"ok": False, "code": 1004, "message": "教师账号不存在或未登录"}
        perm = Permissions.require_course_manage(
            course_id, {"user_id": teacher_id, "role": "teacher"})
        if not perm["ok"]:
            return {"ok": False, "code": perm["code"], "message": perm["message"]}

        items = []
        accepted = duplicates = failed = 0
        # 同一次提交里的重复文件也去重，避免一个批次里同一内容建两遍图
        batch_hashes = {}

        max_size = settings.MAX_UPLOAD_SIZE
        for upload in files:
            original_name = _clean_filename(upload.filename or "未命名")
            # 超限文件必须在读入内存前拒掉：批量上传一次可能带多个大文件，
            # 逐个 `read()` 全部内容再校验会把内存打满（甚至拖垮整个进程）。
            if upload.size is not None and upload.size > max_size:
                items.append({"file_name": original_name, "ok": False,
                              "code": 1002,
                              "message": f"文件大小超限，最大 {max_size // 1024 // 1024}MB"})
                failed += 1
                continue
            try:
                content = await upload.read(max_size + 1)
            except Exception as e:
                items.append({"file_name": original_name, "ok": False,
                              "code": 5001, "message": f"读取上传文件失败: {str(e)}"})
                failed += 1
                continue

            checked = DocumentService._validate_upload(content, original_name)
            if not checked["ok"]:
                items.append({"file_name": checked["file_name"], "ok": False,
                              "code": checked["code"], "message": checked["message"]})
                failed += 1
                continue

            digest = _sha256(content)
            if digest in batch_hashes:
                items.append({"file_name": checked["file_name"], "ok": True,
                              "duplicate": True,
                              "document_id": batch_hashes[digest],
                              "message": "文件已存在，请勿重复上传"})
                duplicates += 1
                continue

            # 同课程内已上传过相同内容：复用原文档，不重复建图（重复提交幂等）。
            # 失败的旧文档、源文件已丢失的旧文档不算可复用（否则重传永远被挡）。
            existing = DocumentService._find_reusable_duplicate(course_id, digest)
            if existing:
                batch_hashes[digest] = existing["doc_id"]
                items.append({"file_name": checked["file_name"], "ok": True,
                              "duplicate": True,
                              "document_id": existing["doc_id"],
                              "status": "existing",
                              "message": "文件已存在，请勿重复上传"})
                duplicates += 1
                continue

            persisted = await DocumentService._persist_document(
                course_id, teacher_id, checked["file_name"], checked["file_type"], content)
            if not persisted["ok"]:
                items.append({"file_name": checked["file_name"], "ok": False,
                              "code": persisted["code"], "message": persisted["message"]})
                failed += 1
                continue

            doc_id = persisted["document_id"]
            batch_hashes[digest] = doc_id
            scheduled = await DocumentService._schedule_processing(doc_id)
            if not scheduled:
                sql_db.update_document(doc_id, graph_status="FAILED",
                                       error_message="文档已在处理队列中")
            items.append({"file_name": checked["file_name"], "ok": True,
                          "duplicate": False, "document_id": doc_id,
                          "status": "queued" if scheduled else "failed_to_queue",
                          "message": ("上传成功，已进入处理队列" if scheduled
                                      else "文件已保存，但处理任务未能启动，请重试")})
            accepted += 1

        return {
            "ok": True, "code": 0, "message": "success",
            "data": {
                "course_id": course_id,
                "total": len(files),
                "accepted": accepted,
                "duplicates": duplicates,
                "failed": failed,
                # 每个元素都是该文件自己的真实结果；处理进度另由文档列表轮询获取
                "items": items,
            },
        }

    # ---------- 失败重试 ----------

    @staticmethod
    async def retry_document(doc_id: int, teacher_id: int) -> dict:
        """重新处理一篇失败/中断的文档（复用已保存的文件，不重复上传）。

        - 已完整成功的文档直接拒绝，绝不重复处理；
        - 正在处理的文档拒绝，避免同一 doc_id 并发写图；
        - 重试前只清理**该文档**已有的图谱与向量，再走完整流水线。
        """
        perm = Permissions.require_document_manage(
            doc_id, {"user_id": teacher_id, "role": "teacher"})
        if not perm["ok"]:
            return {"ok": False, "code": perm["code"], "message": perm["message"]}

        doc = perm["data"]["document"]
        course_id = doc["course_id"]

        if (doc["parse_status"] == "PARSED" and doc["extract_status"] == "COMPLETED"
                and (doc.get("graph_status") or "") == "COMPLETED"):
            return {"ok": False, "code": 4000,
                    "message": "该文档已处理完成，无需重试"}
        # 只认任务注册表（Redis 模式下跨进程共享）：DB 里的 PARSING/EXTRACTING
        # 可能是上次进程崩溃/重启留下的陈旧状态，那种情况恰恰需要允许重试。
        if doc_id in _registry.active_ids():
            return {"ok": False, "code": 4009,
                    "message": "该文档正在处理中，请稍后再试"}

        path = resolve_document_path(doc)
        if not path or not os.path.exists(path):
            return {"ok": False, "code": 2003,
                    "message": "文档源文件不存在，无法重试，请重新上传"}

        # 失败/中断的处理可能已经写入部分节点或旧向量：只清当前文档作用域
        try:
            await asyncio.to_thread(db.delete_document_graph, course_id, doc_id)
        except Exception as e:
            return {"ok": False, "code": 5002,
                    "message": f"清理旧图谱失败，无法重试: {str(e)}"}
        try:
            sql_db.delete_embeddings_by_document(course_id, doc_id)
            sql_db.delete_kp_text_by_document(course_id, doc_id)
            # 重新抽取会让该文档的 kp_id 全部更换：旧收藏/学习记录的 kp_id 将全部失效，
            # 不清就会变成孤儿——前端「共收藏 N 个」计数照算，列表却匹配不到节点。
            sql_db.delete_favorites_by_document(course_id, doc_id)
            sql_db.delete_learning_records_by_document(course_id, doc_id)
        except Exception as e:
            _logger.warning("重试前清理文档向量/收藏/学习记录失败 course_id=%s doc_id=%s: %s",
                            course_id, doc_id, e)

        sql_db.update_document(
            doc_id,
            parse_status="UPLOADED",
            extract_status="PENDING",
            graph_status="PENDING",
            error_message=None,
            entity_count=0,
            relation_count=0,
        )
        # 「重试 = 真的重来」：清掉中间产物与任务行，避免复用上次的解析/抽取结果。
        # （只有启动恢复才复用产物——那是「接着跑」，语义不同。）
        task_state.clear(doc_id)
        try:
            sql_db.delete_document_task(doc_id)
        except Exception:  # noqa: BLE001
            _logger.warning("重试前清理任务行失败 doc_id=%s", doc_id, exc_info=True)
        if not await DocumentService._schedule_processing(doc_id):
            sql_db.update_document(doc_id, graph_status="FAILED",
                                   error_message="文档已在处理队列中")
            return {"ok": False, "code": 4009, "message": "该文档正在处理中，请稍后再试"}

        return {"ok": True, "code": 0, "message": "success",
                "data": {"document_id": doc_id, "course_id": course_id,
                         "status": "queued", "message": "已重新进入处理队列"}}

    @staticmethod
    def list_documents(course_id: int, user_id: int, role: str = "teacher") -> dict:
        """某课程文档列表。

        课程中心改造：由「学生可见全部课程」收紧为「课程成员可见」。
        权限单一事实来源 = Permissions.require_course_content：
        课程创建者 / 协作教师 / 已通过审核的学生成员可读，其余一律 4003。
        """
        perm = Permissions.require_course_content(
            course_id, {"user_id": user_id, "role": role})
        if not perm["ok"]:
            return {"ok": False, "code": perm["code"], "message": perm["message"]}
        docs = sql_db.list_documents_by_course(course_id)
        return {"ok": True, "code": 0, "message": "success",
                "data": [_doc_payload(d) for d in docs]}

    @staticmethod
    def get_document_detail(doc_id: int, user_id: int, role: str = "teacher") -> dict:
        """文档详情（文档 -> 课程 -> 成员关系；课程成员均可查看）"""
        perm = Permissions.require_document_content(
            doc_id, {"user_id": user_id, "role": role})
        if not perm["ok"]:
            return {"ok": False, "code": perm["code"], "message": perm["message"]}
        return {"ok": True, "code": 0, "message": "success",
                "data": _doc_payload(perm["data"]["document"])}

    @staticmethod
    def get_document_content(doc_id: int, user_id: int, role: str = "student") -> dict:
        """在线阅读所需的文件定位信息（只读，不修改任何现有流程）。

        课程中心改造：权限收紧为「课程成员可读」——这正是原先注释里标注的
        「要收紧为『仅已选课程』时，只需改这一处」。教师仅限本人所授课程，
        学生仅限已加入（approved）的课程，二者共用 Permissions 同一判定。

        返回 data 为 {path, file_name, file_type, media_type}，
        仅在后端内部使用真实路径，接口层不会把它返回给客户端。
        """
        perm = Permissions.require_document_content(
            doc_id, {"user_id": user_id, "role": role})
        if not perm["ok"]:
            return {"ok": False, "code": perm["code"], "message": perm["message"]}
        doc = perm["data"]["document"]

        # 路径解析见 core/storage：兼容其他机器写入的绝对路径（随仓库流转的历史行）
        path = resolve_document_path(doc)
        if not path or not os.path.exists(path):
            return {"ok": False, "code": 2003, "message": "文档文件不存在或已被移除，无法在线阅读"}

        return {"ok": True, "code": 0, "message": "success", "data": {
            "path": path,
            "file_name": doc["file_name"],
            "file_type": doc["file_type"],
            "file_size": doc["file_size"],
            "media_type": _media_type_for(doc["file_type"]),
        }}

    @staticmethod
    def delete_document(doc_id: int, teacher_id: int) -> dict:
        """删除文档及其全部文档级资源（**教师入口**：校验课程归属）。

        仅该课程教师（创建者 / 已通过的协作教师）可调用：权限判定走
        Permissions.require_document_manage，学生与课程外的人一律 4003。
        管理员走独立的 delete_document_by_admin（见下），本函数不提供任何
        「跳过校验」的参数——普通业务调用方无法通过构造参数取得管理员权限。
        """
        perm = Permissions.require_document_manage(
            doc_id, {"user_id": teacher_id, "role": "teacher"})
        if not perm["ok"]:
            return {"ok": False, "code": perm["code"], "message": perm["message"]}
        return DocumentService._delete_document_cascade(perm["data"]["document"])

    @staticmethod
    def delete_document_by_admin(doc_id: int, admin: dict) -> dict:
        """删除文档（**管理员入口**：平台资源治理）。

        与教师入口共用同一条 _delete_document_cascade 级联清理，
        差别只在授权方式：

        - 不接受布尔开关。参数是**已认证的主体**（要求 role == 'admin'），
          且本函数自己再断言一次角色——不能靠「传个 True」就获得管理员权限；
        - 调用链固定为 Admin API -> require_admin -> AdminService -> 本函数，
          api/documents.py 与任何教师/学生业务都不经过这里。

        为什么管理员需要独立入口而不是复用 require_document_manage：
        管理员不属于任何课程的成员（can_manage 恒为 False），复用会被一律拒绝。

        注意：这里只放宽「谁是调用者」的判定，**级联清理的顺序与完整性约束
        与教师入口逐字节相同**——不为管理员方便而留下孤立文件或 Neo4j 残留。
        """
        if not admin or admin.get("role") != "admin":
            return {"ok": False, "code": 4003,
                    "message": "无权限：仅管理员可执行平台资源治理"}
        doc = sql_db.get_document(int(doc_id)) if str(doc_id).lstrip("-").isdigit() else None
        if doc is None:
            return {"ok": False, "code": 2002, "message": f"文档不存在: doc_id={doc_id}"}
        _logger.info("管理员 %s 删除文档: doc_id=%s", admin.get("username"), doc_id)
        return DocumentService._delete_document_cascade(doc)

    @staticmethod
    def _delete_document_cascade(doc: dict) -> dict:
        """文档级级联清理的**唯一实现**（教师入口与管理员入口共用）。

        Phase 8C：按顺序清理 Neo4j 图谱 → SQLite 向量 → 学习记录 → 收藏 →
        题库 → 本地文件 → 文档记录。每步幂等可重试；任一步失败返回明确错误，
        不假装全部删除成功。绝不误删同课程其他文档的图谱/向量/学习记录/收藏
        （均按 course_id + document_id 限定）。
        """
        doc_id = doc["doc_id"]
        if sql_db._query_one("""SELECT 1 FROM t_task_paper p JOIN t_question q ON p.question_id=q.question_id
                WHERE p.document_id=? OR q.document_id=?""", (doc_id,doc_id)):
            return {"ok": False, "code": 4009, "message": "已发布作业依赖此资料，无法删除"}
        cid = doc["course_id"]

        # 正在后台处理时拒绝删除：删除先删图、后台任务随后继续入图，节点会写进
        # 已不存在的 (course_id, document_id)，且文档行消失后再无接口能清理它们。
        # 只认任务注册表（Redis 模式下跨进程共享）——失联心跳的陈旧条目不在其中，仍允许删除。
        if int(doc_id) in _registry.active_ids():
            return {"ok": False, "code": 4009,
                    "message": "文档正在处理中，请等待处理完成后再删除"}

        # 1. Neo4j 图谱（节点 + 关系；仅当前文档）
        try:
            removed_nodes, removed_edges = db.delete_document_graph(cid, doc_id)
        except Exception as e:
            return {"ok": False, "code": 5002, "message": f"删除文档图谱失败: {str(e)}"}

        # 2. SQLite 向量 + 图谱文本缓存
        try:
            removed_embeddings = sql_db.delete_embeddings_by_document(cid, doc_id)
            sql_db.delete_kp_text_by_document(cid, doc_id)
        except Exception as e:
            return {"ok": False, "code": 5002, "message": f"删除文档向量失败: {str(e)}"}

        # 3. 学习记录
        try:
            removed_records = sql_db.delete_learning_records_by_document(cid, doc_id)
        except Exception as e:
            return {"ok": False, "code": 5002, "message": f"删除文档学习记录失败: {str(e)}"}

        # 4. 收藏
        try:
            removed_favorites = sql_db.delete_favorites_by_document(cid, doc_id)
        except Exception as e:
            return {"ok": False, "code": 5002, "message": f"删除文档收藏失败: {str(e)}"}

        # 4.2 处理任务的中间产物与任务行（阶段 4）：文档都不在了，产物没有意义，
        # 留着还会在「重建图谱」扫描时被误认为可复用。
        try:
            task_state.clear(doc_id)
            sql_db.delete_document_task(doc_id)
        except Exception:  # noqa: BLE001 - 清理失败不该阻止删除（文件/行可后续再清）
            _logger.warning("删除文档时清理任务产物失败 doc_id=%s", doc_id, exc_info=True)

        # 4.5 题库：答题记录 → 题目收藏 → 该文档题目
        # 顺序敏感（t_answer_record / t_question_favorite 均外键指向 t_question）：
        # 必须先删子表再删题目；课程通用题（document_id IS NULL）刻意保留，不随文档删除而消失。
        try:
            removed_answers = sql_db.delete_answers_by_document(cid, doc_id)
            removed_question_favorites = sql_db.delete_question_favorites_by_document(cid, doc_id)
            removed_questions = sql_db.delete_questions_by_document(cid, doc_id)
        except Exception as e:
            return {"ok": False, "code": 5002, "message": f"删除文档题库数据失败: {str(e)}"}

        # 4.7 题目导入批次：document_id 只是普通列（无外键、不在自动级联里），
        # 不显式清理会在「导入历史」里留下指向已删文档的孤儿批次。
        try:
            removed_import_batches = sql_db.delete_import_batches_by_document(cid, doc_id)
        except Exception as e:
            return {"ok": False, "code": 5002, "message": f"删除文档题目导入批次失败: {str(e)}"}

        # 4.8 文档级知识融合数据（run / candidate / map / conflict / scope）
        # 融合映射按 kp_id 指向本文件的节点，文档一删这些 kp_id 就再无意义；
        # 留下不清理会让 t_kp_fusion_map 里堆积指向不存在节点的"僵尸映射"。
        # 纯 SQLite 操作，不触碰 Neo4j；必须排在 DELETE FROM t_document 之前。
        try:
            removed_fusion = sql_db.delete_fusion_by_document(cid, doc_id)
        except Exception as e:
            return {"ok": False, "code": 5002, "message": f"删除文档融合记录失败: {str(e)}"}

        # 5. 本地文件（不存在视为已删，幂等）
        # 同样走路径解析：历史行的 file_path 可能是其他机器的路径，只按原值判断会漏删本机文件
        path = resolve_document_path(doc)
        if path and os.path.exists(path):
            try:
                os.remove(path)
            except OSError:
                pass

        # 6. 文档记录
        sql_db.delete_document(doc_id)

        return {"ok": True, "code": 0, "message": "success", "data": {
            "doc_id": doc_id,
            "course_id": cid,
            "deleted": True,
            "removed_nodes": removed_nodes,
            "removed_edges": removed_edges,
            "removed_embeddings": removed_embeddings,
            "removed_records": removed_records,
            "removed_favorites": removed_favorites,
            "removed_questions": removed_questions,
            "removed_question_favorites": removed_question_favorites,
            "removed_answers": removed_answers,
            "removed_import_batches": removed_import_batches,
            "removed_fusion": removed_fusion,
        }}

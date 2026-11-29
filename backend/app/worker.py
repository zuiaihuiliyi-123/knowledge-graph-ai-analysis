"""ARQ worker 入口（TASK_QUEUE=arq 时使用）。

文档解析/抽取/建图是 LLM 外部调用级的长任务。默认 local 模式下它们跑在 Web 进程
的 asyncio 后台任务里（单进程够用）；arq 模式把它们挪到独立 worker 进程：

- Web 进程只负责入队（`_schedule_processing` → `enqueue_job`），不再承担长任务；
- 多副本部署时 worker 水平扩展，任务不会随某个 Web 副本重启而丢失；
- 「正在处理」注册表走 Redis 共享（core/cache.py 的 RunningRegistry），
  启动恢复不会再把别的实例正在处理的文档误标 FAILED。

启动（backend/ 目录下）：

    python -m arq app.worker.WorkerSettings
"""
from .core.cache import arq_redis_settings


async def process_document(ctx, doc_id, resume=False):
    """ARQ 任务函数：对一篇文档执行 解析→抽取→入图（与 Web 本地模式同一入口）。"""
    from .services.document_service import DocumentService
    await DocumentService._run_document_task(int(doc_id), resume=bool(resume))


class WorkerSettings:
    functions = [process_document]
    redis_settings = arq_redis_settings()

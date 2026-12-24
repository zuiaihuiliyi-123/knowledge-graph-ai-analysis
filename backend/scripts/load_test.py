"""轻量压力测试脚本（P1：压力测试及性能监控）。

用法示例（需先启动后端；登录只做一次，不在热循环里反复登录，避免触发登录失败锁定）：

    cd backend
    python scripts/load_test.py --base-url http://127.0.0.1:8000 \\
        --username demo_teacher --password *** --course-id 65 \\
        --concurrency 1,5,20 --duration 5 --paths health

设计取舍：
- 只读场景（`/health`、课程列表、数据总览、教学监测、学情分析），**不写库**、不调大模型；
- 压测数据是「服务真实响应」：状态码、耗时分位、RPS、错误率；
- 结果写入 `backend/eval_data/perf/load_<时间戳>.json`（含原始统计，便于与性能报告对照）；
- 分位用与 `core/metrics.py` 相同的线性插值法，口径一致。
"""
import argparse
import asyncio
import json
import os
import time
from datetime import datetime

import httpx

DEFAULT_PATHS = {
    "health": "/health",
    "courses": "/api/v1/courses",
    "dashboard": "/api/v1/dashboard/stats",
}
AUTH_REQUIRED = ("courses", "dashboard", "teacher_progress", "kp_mastery")


def _percentile(values: list, p: float) -> float:
    if not values:
        return 0.0
    vals = sorted(values)
    k = (len(vals) - 1) * p / 100.0
    lo = int(k)
    hi = min(lo + 1, len(vals) - 1)
    if lo == hi:
        return round(vals[lo], 1)
    return round(vals[lo] + (vals[hi] - vals[lo]) * (k - lo), 1)


def _stats(latencies: list, errors: int, duration: float, status_counts: dict) -> dict:
    total = len(latencies)
    return {
        "requests": total,
        "rps": round(total / duration, 1) if duration > 0 else 0.0,
        "errors": errors,
        "error_rate": round(errors / total * 100, 2) if total else 0.0,
        "avg_ms": round(sum(latencies) / total, 1) if total else 0.0,
        "p50_ms": _percentile(latencies, 50),
        "p95_ms": _percentile(latencies, 95),
        "p99_ms": _percentile(latencies, 99),
        "max_ms": round(max(latencies), 1) if latencies else 0.0,
        "status_codes": status_counts,
    }


async def _run_level(client: httpx.AsyncClient, label: str, url: str, headers: dict,
                     concurrency: int, duration: float) -> dict:
    latencies, status_counts = [], {}
    errors = 0
    deadline = time.perf_counter() + duration
    lock = asyncio.Lock()

    async def worker():
        nonlocal errors
        while time.perf_counter() < deadline:
            started = time.perf_counter()
            try:
                resp = await client.get(url, headers=headers)
                elapsed = (time.perf_counter() - started) * 1000
                code = resp.status_code
            except httpx.HTTPError:
                elapsed = (time.perf_counter() - started) * 1000
                code = 0
            async with lock:
                latencies.append(elapsed)
                status_counts[code] = status_counts.get(code, 0) + 1
                if code == 0 or code >= 400:
                    errors += 1

    started_at = time.perf_counter()
    await asyncio.gather(*[worker() for _ in range(concurrency)])
    elapsed = time.perf_counter() - started_at
    result = {"label": label, "url": url, "concurrency": concurrency,
              "duration_s": round(elapsed, 2)}
    result.update(_stats(latencies, errors, elapsed, {str(k): v for k, v in status_counts.items()}))
    return result


async def run(args) -> dict:
    base = args.base_url.rstrip("/")
    headers = {}
    if args.username:
        async with httpx.AsyncClient(timeout=15) as client:
            login = await client.post(f"{base}/api/v1/auth/login",
                                      json={"username": args.username, "password": args.password})
            if login.status_code != 200 or login.json().get("code") != 0:
                raise SystemExit(f"登录失败：HTTP {login.status_code} {login.text[:200]}")
            token = login.json()["data"]["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

    scenarios = dict(DEFAULT_PATHS)
    if args.course_id:
        scenarios["teacher_progress"] = (
            f"/api/v1/teacher/students/progress?course_id={args.course_id}")
        scenarios["kp_mastery"] = (
            f"/api/v1/teacher/analytics/kp-mastery?course_id={args.course_id}")
    selected = args.paths or list(scenarios)
    unknown = [p for p in selected if p not in scenarios]
    if unknown:
        raise SystemExit(f"未知场景：{unknown}；可选：{list(scenarios)}")

    levels = [int(x) for x in str(args.concurrency).split(",") if x.strip()]
    results = []
    async with httpx.AsyncClient(timeout=30) as client:
        for name in selected:
            url = base + scenarios[name]
            needs_auth = name in AUTH_REQUIRED
            if needs_auth and not headers:
                raise SystemExit(f"场景 {name} 需要登录：请提供 --username / --password")
            use_headers = headers if needs_auth else {}
            for concurrency in levels:
                results.append(await _run_level(client, name, url, use_headers,
                                                concurrency, args.duration))
                row = results[-1]
                print(f"[{name:>16}] c={concurrency:<3} rps={row['rps']:<7} "
                      f"p50={row['p50_ms']:<7} p95={row['p95_ms']:<7} p99={row['p99_ms']:<7} "
                      f"err={row['error_rate']}%  status={row['status_codes']}")
    return {
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "base_url": base,
        "concurrency_levels": levels,
        "duration_per_level_s": args.duration,
        "note": "只读场景压测；登录只做一次；单进程 uvicorn 下指标为该进程视角。",
        "results": results,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="轻量只读压力测试（健康检查 / 列表 / 学情接口）")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--username", default="")
    parser.add_argument("--password", default="")
    parser.add_argument("--course-id", default="", help="教学监测/学情场景需要的课程 ID")
    parser.add_argument("--concurrency", default="1,5,20", help="并发梯度，逗号分隔")
    parser.add_argument("--duration", type=float, default=5.0, help="每个并发档位的持续秒数")
    parser.add_argument("--paths", nargs="*", default=None,
                        help="只跑指定场景：health courses dashboard teacher_progress kp_mastery")
    parser.add_argument("--out", default=None, help="结果 JSON 输出路径（默认 eval_data/perf/）")
    args = parser.parse_args(argv)

    summary = asyncio.run(run(args))
    out = args.out
    if not out:
        out_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                               "eval_data", "perf")
        os.makedirs(out_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        out = os.path.join(out_dir, f"load_{stamp}.json")
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        json.dump(summary, fh, ensure_ascii=False, indent=2)
    print(f"\n结果已写入：{out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

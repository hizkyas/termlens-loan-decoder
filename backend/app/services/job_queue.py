"""Async job queue & SSE progress manager.

Supports Redis-backed state when REDIS_URL is configured and an in-process
ThreadPoolExecutor fallback for zero-dependency local dev and testing.
"""

from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from typing import Any, Callable

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_executor: ThreadPoolExecutor | None = ThreadPoolExecutor(max_workers=4, thread_name_prefix="termlens-worker")
_executor_lock = threading.Lock()
_jobs_lock = threading.Lock()
_local_jobs: dict[str, dict[str, Any]] = {}
_MAX_LOCAL_JOBS = 500


def _get_executor() -> ThreadPoolExecutor:
    global _executor
    with _executor_lock:
        if _executor is None:
            _executor = ThreadPoolExecutor(max_workers=4, thread_name_prefix="termlens-worker")
        return _executor


def shutdown_executor(wait: bool = True) -> None:
    """Gracefully drain background worker threads on application shutdown."""
    global _executor
    with _executor_lock:
        if _executor is not None:
            _executor.shutdown(wait=wait, cancel_futures=False)
            _executor = None


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get_redis():
    settings = get_settings()
    redis_url = getattr(settings, "redis_url", "")
    if not redis_url:
        return None
    try:
        import redis  # type: ignore

        return redis.Redis.from_url(redis_url, decode_responses=True)
    except Exception as exc:
        logger.warning("Redis unavailable (%s); using in-process job store.", exc)
        return None


def _save_job(job: dict[str, Any]) -> None:
    r = _get_redis()
    if r is not None:
        try:
            r.setex(f"termlens:job:{job['job_id']}", 3600, json.dumps(job))
        except Exception as exc:
            logger.warning("Failed to write job to Redis: %s", exc)
    with _jobs_lock:
        _local_jobs[job["job_id"]] = dict(job)
        if len(_local_jobs) > _MAX_LOCAL_JOBS:
            terminal_ids = [
                jid for jid, j in _local_jobs.items() if j.get("status") in ("completed", "failed")
            ]
            for jid in terminal_ids[: len(_local_jobs) - _MAX_LOCAL_JOBS]:
                _local_jobs.pop(jid, None)


def get_job(job_id: str, user_id: str | None = None) -> dict[str, Any] | None:
    r = _get_redis()
    job = None
    if r is not None:
        try:
            raw = r.get(f"termlens:job:{job_id}")
            if raw:
                job = json.loads(raw)
        except Exception:
            job = None
    if job is None:
        with _jobs_lock:
            job = _local_jobs.get(job_id)
            if job is not None:
                job = dict(job)
    if job is None:
        return None
    if user_id and job.get("user_id") != user_id:
        return None
    return job


def update_job(
    job_id: str,
    *,
    status: str | None = None,
    stage: str | None = None,
    progress_pct: int | None = None,
    agreement_id: str | None = None,
    error: str | None = None,
) -> dict[str, Any] | None:
    job = get_job(job_id)
    if job is None:
        return None
    if status is not None:
        job["status"] = status
    if stage is not None:
        job["stage"] = stage
    if progress_pct is not None:
        job["progress_pct"] = progress_pct
    if agreement_id is not None:
        job["agreement_id"] = agreement_id
    if error is not None:
        job["error"] = error
    job["updated_at"] = _utcnow()
    _save_job(job)
    return job


def enqueue_job(
    user_id: str,
    filename: str,
    fn: Callable[[Callable[[str, int], None]], str],
) -> dict[str, Any]:
    job_id = str(uuid.uuid4())
    job = {
        "job_id": job_id,
        "user_id": user_id,
        "filename": filename,
        "status": "queued",
        "stage": "queued",
        "progress_pct": 5,
        "agreement_id": None,
        "error": None,
        "created_at": _utcnow(),
        "updated_at": _utcnow(),
    }
    _save_job(job)

    def _progress(stage: str, pct: int) -> None:
        update_job(job_id, status="processing", stage=stage, progress_pct=pct)

    def _runner() -> None:
        try:
            _progress("parsing_pdf", 20)
            agreement_id = fn(_progress)
            update_job(
                job_id,
                status="completed",
                stage="completed",
                progress_pct=100,
                agreement_id=agreement_id,
            )
        except Exception as exc:
            logger.exception("Async job %s failed: %s", job_id, exc)
            update_job(
                job_id,
                status="failed",
                stage="failed",
                progress_pct=100,
                error=str(exc),
            )

    _get_executor().submit(_runner)
    return job


def iter_job_sse_events(job_id: str, user_id: str, timeout_s: float = 45.0):
    """Yield Server-Sent Events (SSE) until job reaches terminal state or times out."""
    deadline = time.monotonic() + timeout_s
    last_payload = ""
    while time.monotonic() < deadline:
        job = get_job(job_id, user_id=user_id)
        if job is None:
            yield f"event: error\ndata: {json.dumps({'detail': 'Job not found'})}\n\n"
            return
        serialized = json.dumps(job)
        if serialized != last_payload:
            yield f"event: progress\ndata: {serialized}\n\n"
            last_payload = serialized
        if job["status"] in ("completed", "failed"):
            return
        time.sleep(0.15)

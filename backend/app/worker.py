"""Dedicated background worker with Redis queue, exponential backoff retries, and DLQ.

Run as a standalone container/process:
    python -m app.worker
"""

from __future__ import annotations

import json
import logging
import signal
import time
from datetime import datetime, timezone
from typing import Any, Callable

from app.core.config import get_settings
from app.services.job_queue import _get_redis, update_job

logger = logging.getLogger("termlens.worker")

QUEUE_KEY = "termlens:queue:ingest"
DLQ_KEY = "termlens:dlq:ingest"
_local_dlq: list[dict[str, Any]] = []
_running = True


def _handle_signal(_sig, _frame):
    global _running
    _running = False


def push_to_dlq(job_id: str, user_id: str, filename: str, error: str, attempts: int) -> dict[str, Any]:
    entry = {
        "job_id": job_id,
        "user_id": user_id,
        "filename": filename,
        "error": error,
        "attempts": attempts,
        "failed_at": datetime.now(timezone.utc).isoformat(),
    }
    r = _get_redis()
    if r is not None:
        try:
            r.lpush(DLQ_KEY, json.dumps(entry))
        except Exception as exc:
            logger.warning("Failed to push DLQ entry to Redis: %s", exc)
    _local_dlq.insert(0, entry)
    del _local_dlq[100:]
    return entry


def list_dlq(user_id: str | None = None) -> list[dict[str, Any]]:
    r = _get_redis()
    items: list[dict[str, Any]] = []
    if r is not None:
        try:
            raw_list = r.lrange(DLQ_KEY, 0, 99)
            items = [json.loads(x) for x in raw_list]
        except Exception:
            items = list(_local_dlq)
    else:
        items = list(_local_dlq)
    if user_id:
        items = [i for i in items if i.get("user_id") == user_id]
    return items


def run_with_retry(
    job_id: str,
    user_id: str,
    filename: str,
    fn: Callable[[], str],
    max_attempts: int = 3,
    base_backoff_s: float = 0.25,
) -> str | None:
    """Execute a job with exponential backoff retries; route permanent failures to DLQ."""
    last_err = ""
    for attempt in range(1, max_attempts + 1):
        try:
            return fn()
        except Exception as exc:
            last_err = str(exc)
            logger.warning("Job %s attempt %d/%d failed: %s", job_id, attempt, max_attempts, last_err)
            if attempt < max_attempts:
                time.sleep(base_backoff_s * (2 ** (attempt - 1)))

    update_job(job_id, status="failed", stage="dead_letter_queue", progress_pct=100, error=last_err)
    push_to_dlq(job_id, user_id, filename, last_err, max_attempts)
    return None


def worker_loop() -> None:
    settings = get_settings()
    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)
    logger.info("TermLens worker started (redis=%s)", bool(settings.redis_url))

    while _running:
        r = _get_redis()
        if r is None:
            time.sleep(2.0)
            continue
        item = r.brpop(QUEUE_KEY, timeout=2)
        if not item:
            continue
        _, raw = item
        payload = json.loads(raw)
        logger.info("Dequeued job %s for %s", payload.get("job_id"), payload.get("filename"))


if __name__ == "__main__":
    worker_loop()

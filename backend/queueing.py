from __future__ import annotations

from datetime import datetime, timezone
from functools import lru_cache
from typing import Any

from redis import Redis
from rq import Queue
from rq.exceptions import NoSuchJobError
from rq.job import Job
from rq.registry import StartedJobRegistry

from backend.config import Settings


class JobNotFoundError(LookupError):
    pass


def _iso(value: datetime | None) -> str | None:
    return value.isoformat() if value else None


def _status_value(value: Any) -> str:
    return value.value if hasattr(value, "value") else str(value)


@lru_cache
def redis_connection(redis_url: str) -> Redis:
    # RQ uses pickle internally, so decode_responses must remain disabled.
    return Redis.from_url(redis_url)


def get_queue(settings: Settings) -> Queue:
    return Queue(
        settings.queue_name,
        connection=redis_connection(settings.redis_url),
        default_timeout=settings.job_timeout_seconds,
    )


def enqueue_indexing_job(
    job_id: str,
    uploads: list[dict[str, Any]],
    settings: Settings,
) -> Job:
    now = datetime.now(timezone.utc).isoformat()
    files = [
        {"filename": item["filename"], "size_bytes": item["size_bytes"]}
        for item in uploads
    ]
    meta = {
        "status": "queued",
        "stage": "queued",
        "message": "Indexing job is waiting for the worker.",
        "files": files,
        "events": [
            {
                "id": 1,
                "timestamp": now,
                "status": "queued",
                "stage": "queued",
                "message": "Indexing job is waiting for the worker.",
                "details": {},
            }
        ],
        "next_event_id": 2,
        "error": None,
    }
    return get_queue(settings).enqueue(
        "backend.tasks.run_indexing_job",
        uploads,
        job_id=job_id,
        job_timeout=settings.job_timeout_seconds,
        result_ttl=settings.result_ttl_seconds,
        failure_ttl=settings.failure_ttl_seconds,
        description=f"Index {len(uploads)} uploaded file(s)",
        meta=meta,
    )


def _failure_message(job: Job) -> str | None:
    if not job.exc_info:
        return None
    lines = [line.strip() for line in job.exc_info.splitlines() if line.strip()]
    return lines[-1] if lines else "Indexing worker failed."


def fetch_job_snapshot(job_id: str, settings: Settings) -> dict[str, Any]:
    try:
        job = Job.fetch(job_id, connection=redis_connection(settings.redis_url))
    except NoSuchJobError as error:
        raise JobNotFoundError(job_id) from error

    rq_status = _status_value(job.get_status(refresh=True))
    meta = job.get_meta(refresh=True) or {}
    status = meta.get("status", "queued")
    if rq_status == "failed":
        status = "failed"
    elif rq_status == "canceled":
        status = "canceled"

    result = job.result if rq_status == "finished" else None
    return {
        "job_id": job.id,
        "status": status,
        "rq_status": rq_status,
        "stage": meta.get("stage", rq_status),
        "message": meta.get("message", ""),
        "files": meta.get("files", []),
        "events": meta.get("events", []),
        "result": result if isinstance(result, dict) else None,
        "error": meta.get("error")
        or (_failure_message(job) if rq_status == "failed" else None),
        "enqueued_at": _iso(job.enqueued_at),
        "started_at": _iso(job.started_at),
        "ended_at": _iso(job.ended_at),
    }


def is_indexing_active(settings: Settings) -> bool:
    connection = redis_connection(settings.redis_url)
    queue = get_queue(settings)
    started = StartedJobRegistry(settings.queue_name, connection=connection)
    return queue.count > 0 or started.count > 0


def ping_redis(settings: Settings) -> bool:
    return bool(redis_connection(settings.redis_url).ping())

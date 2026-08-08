from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from rq import get_current_job

from backend.config import get_settings
from backend.pipeline import run_indexing_pipeline

_MAX_EVENTS = 100


def _update_job(
    status: str,
    stage: str,
    message: str,
    details: dict[str, Any] | None = None,
    error: str | None = None,
) -> None:
    job = get_current_job()
    if job is None:
        return

    event_id = int(job.meta.get("next_event_id", 1))
    event = {
        "id": event_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "status": status,
        "stage": stage,
        "message": message,
        "details": details or {},
    }
    events = list(job.meta.get("events", []))
    events.append(event)
    job.meta.update(
        {
            "status": status,
            "stage": stage,
            "message": message,
            "events": events[-_MAX_EVENTS:],
            "next_event_id": event_id + 1,
            "error": error,
        }
    )
    job.save_meta()


def run_indexing_job(uploads: list[dict[str, Any]]) -> dict[str, Any]:
    settings = get_settings()

    def progress(
        status: str,
        stage: str,
        message: str,
        details: dict[str, Any],
    ) -> None:
        _update_job(status, stage, message, details)

    _update_job("running", "starting", "Indexing worker started the job.")
    try:
        result = run_indexing_pipeline(uploads, settings, progress)
    except Exception as error:
        _update_job(
            "failed",
            "failed",
            "Indexing stopped because a pipeline stage raised an error.",
            error=str(error),
        )
        raise

    final_status = result["status"]
    message = {
        "succeeded": "All uploaded files were indexed successfully.",
        "partial": "Indexing completed with one or more warnings.",
        "failed": "The uploaded files could not be indexed.",
    }[final_status]
    _update_job(
        final_status, "completed", message, {"issue_count": len(result["issues"])}
    )
    return result

from __future__ import annotations

import asyncio
import json
import re
import shutil
from pathlib import Path
from typing import Annotated, Any
from uuid import uuid4

from fastapi import FastAPI, File, Header, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import WithJsonSchema

from backend import queueing
from backend.config import Settings, get_settings
from backend.models import (
    HealthResponse,
    JobCreated,
    JobStatusResponse,
    QuestionRequest,
    UploadReceipt,
)


_SAFE_FILENAME = re.compile(r"[^A-Za-z0-9._-]+")
_TERMINAL = {"succeeded", "partial", "failed", "canceled"}
_BinaryUpload = Annotated[
    UploadFile, WithJsonSchema({"type": "string", "format": "binary"})
]


def _sanitize_filename(filename: str | None) -> str:
    basename = Path(filename or "").name.strip()
    sanitized = _SAFE_FILENAME.sub("_", basename).strip("._")
    return sanitized or "upload.pdf"


async def _save_upload(upload: UploadFile, destination: Path, max_bytes: int) -> int:
    size = 0
    with destination.open("wb") as target:
        while chunk := await upload.read(1024 * 1024):
            size += len(chunk)
            if size > max_bytes:
                raise HTTPException(
                    status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                    detail=f"{upload.filename!r} exceeds the per-file upload limit.",
                )
            target.write(chunk)
    if size == 0:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"{upload.filename!r} is empty.",
        )
    return size


def create_app(settings: Settings | None = None) -> FastAPI:
    active = settings or get_settings()
    app = FastAPI(
        title="Architecture 1 Knowledge-Graph RAG API",
        version="0.1.0",
        description=(
            "Index PDFs with the Architecture 1 parent/child pipeline and compare "
            "vector-only and hybrid RAG through one traced API."
        ),
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(active.allowed_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST"],
        allow_headers=["*"],
    )

    @app.get("/health/live", response_model=HealthResponse, tags=["health"])
    def live() -> HealthResponse:
        return HealthResponse()

    @app.get("/health/ready", response_model=HealthResponse, tags=["health"])
    def ready() -> HealthResponse:
        try:
            queueing.ping_redis(active)
        except Exception as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Redis is unavailable: {error}",
            ) from error
        return HealthResponse()

    @app.post(
        "/api/v1/indexing-jobs",
        response_model=JobCreated,
        status_code=status.HTTP_202_ACCEPTED,
        tags=["indexing"],
    )
    async def create_indexing_job(
        files: Annotated[list[_BinaryUpload], File(description="PDFs to index")],
    ) -> JobCreated:
        if not files:
            raise HTTPException(status_code=422, detail="At least one PDF is required.")
        if len(files) > active.max_files_per_job:
            raise HTTPException(
                status_code=413,
                detail=f"At most {active.max_files_per_job} PDFs are allowed per job.",
            )
        names = [_sanitize_filename(item.filename) for item in files]
        duplicate_names = sorted(
            {name for name in names if names.count(name) > 1}
        )
        if duplicate_names:
            raise HTTPException(
                status_code=422,
                detail={
                    "duplicate_filenames": duplicate_names,
                    "message": "Architecture 1 document IDs are filename-derived.",
                },
            )
        unsupported = [name for name in names if Path(name).suffix.lower() != ".pdf"]
        if unsupported:
            raise HTTPException(
                status_code=415,
                detail={"unsupported_files": unsupported, "supported_extensions": [".pdf"]},
            )

        job_id = str(uuid4())
        job_dir = active.upload_dir / job_id
        uploads: list[dict[str, Any]] = []
        try:
            job_dir.mkdir(parents=True, exist_ok=False)
            for index, (upload, safe_name) in enumerate(zip(files, names), 1):
                stored_name = f"{index:03d}-{safe_name}"
                size = await _save_upload(
                    upload, job_dir / stored_name, active.max_upload_bytes
                )
                uploads.append(
                    {
                        "filename": safe_name,
                        "stored_filename": stored_name,
                        "path": str(Path(job_id) / stored_name),
                        "size_bytes": size,
                    }
                )
            queueing.enqueue_indexing_job(job_id, uploads, active)
        except HTTPException:
            shutil.rmtree(job_dir, ignore_errors=True)
            raise
        except Exception as error:
            shutil.rmtree(job_dir, ignore_errors=True)
            raise HTTPException(
                status_code=503, detail=f"Could not enqueue the indexing job: {error}"
            ) from error
        finally:
            for upload in files:
                await upload.close()

        return JobCreated(
            job_id=job_id,
            files=[
                UploadReceipt(
                    filename=str(item["filename"]), size_bytes=int(item["size_bytes"])
                )
                for item in uploads
            ],
            status_url=f"/api/v1/indexing-jobs/{job_id}",
            events_url=f"/api/v1/indexing-jobs/{job_id}/events",
        )

    @app.get(
        "/api/v1/indexing-jobs/{job_id}",
        response_model=JobStatusResponse,
        tags=["indexing"],
    )
    def get_indexing_job(job_id: str) -> JobStatusResponse:
        try:
            return JobStatusResponse.model_validate(
                queueing.fetch_job_snapshot(job_id, active)
            )
        except queueing.JobNotFoundError as error:
            raise HTTPException(status_code=404, detail="Indexing job not found.") from error

    @app.get("/api/v1/indexing-jobs/{job_id}/events", tags=["indexing"])
    async def stream_indexing_job(
        job_id: str,
        last_event_id: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
    ) -> StreamingResponse:
        try:
            await asyncio.to_thread(queueing.fetch_job_snapshot, job_id, active)
        except queueing.JobNotFoundError as error:
            raise HTTPException(status_code=404, detail="Indexing job not found.") from error
        try:
            cursor = int(last_event_id) if last_event_id is not None else 0
        except ValueError as error:
            raise HTTPException(status_code=400, detail="Last-Event-ID must be an integer.") from error

        async def events():
            nonlocal cursor
            idle = 0
            while True:
                snapshot = await asyncio.to_thread(
                    queueing.fetch_job_snapshot, job_id, active
                )
                for event in snapshot["events"]:
                    event_id = int(event["id"])
                    if event_id <= cursor:
                        continue
                    cursor = event_id
                    idle = 0
                    data = json.dumps(event, ensure_ascii=False, separators=(",", ":"))
                    yield f"id: {event_id}\nevent: progress\nretry: 2000\ndata: {data}\n\n"
                if snapshot["status"] in _TERMINAL:
                    break
                idle += 1
                if idle >= 15:
                    idle = 0
                    yield ": keep-alive\n\n"
                await asyncio.sleep(active.sse_poll_seconds)

        return StreamingResponse(
            events(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
        )

    @app.post("/api/v1/questions", tags=["questions"])
    def ask_question(request: QuestionRequest) -> dict[str, Any]:
        try:
            if queueing.is_indexing_active(active):
                raise HTTPException(
                    status_code=409,
                    detail="The Architecture 1 corpus is being indexed. Retry when it completes.",
                )
        except HTTPException:
            raise
        except Exception as error:
            raise HTTPException(
                status_code=503, detail=f"Could not inspect the indexing queue: {error}"
            ) from error
        from backend.rag_service import ask

        return ask(request, active)

    return app


app = create_app()

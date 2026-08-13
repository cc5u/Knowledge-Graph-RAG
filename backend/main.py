from __future__ import annotations

import asyncio
import json
import re
import shutil
from pathlib import Path
from typing import Annotated
from uuid import uuid4

from fastapi import FastAPI, File, Header, HTTPException, Response, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import WithJsonSchema

from backend import entities, queueing
from backend.config import Settings, get_settings
from backend.models import (
    EntityDetailResponse,
    HealthResponse,
    JobCreated,
    JobStatusResponse,
    QuestionRequest,
    UploadReceipt,
)
from rag.schema import RagAnswer

_SAFE_FILENAME = re.compile(r"[^A-Za-z0-9._-]+")
_TERMINAL_STATUSES = {"succeeded", "partial", "failed", "canceled"}
_SUPPORTED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".heic"}
_BinaryUpload = Annotated[
    UploadFile,
    WithJsonSchema({"type": "string", "format": "binary"}),
]


def _sanitize_filename(filename: str | None) -> str:
    basename = Path(filename or "").name.strip()
    sanitized = _SAFE_FILENAME.sub("_", basename).strip("._")
    return sanitized or "upload"


async def _save_upload(
    upload: UploadFile,
    destination: Path,
    max_bytes: int,
) -> int:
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
    active_settings = settings or get_settings()
    app = FastAPI(
        title="Knowledge-Graph RAG API",
        version="0.1.0",
        description="Upload and index course material, then query it with GraphRAG.",
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(active_settings.allowed_origins),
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
            queueing.ping_redis(active_settings)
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
        files: Annotated[list[_BinaryUpload], File(description="Documents to index")],
    ) -> JobCreated:
        if not files:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="At least one file is required.",
            )
        if len(files) > active_settings.max_files_per_job:
            raise HTTPException(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"At most {active_settings.max_files_per_job} files are allowed per job.",
            )

        prepared_names = [_sanitize_filename(item.filename) for item in files]
        unsupported = [
            name
            for name in prepared_names
            if Path(name).suffix.lower() not in _SUPPORTED_EXTENSIONS
        ]
        if unsupported:
            raise HTTPException(
                status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                detail={
                    "unsupported_files": unsupported,
                    "supported_extensions": sorted(_SUPPORTED_EXTENSIONS),
                },
            )

        job_id = str(uuid4())
        job_upload_dir = active_settings.upload_dir / job_id
        uploads: list[dict[str, object]] = []
        try:
            job_upload_dir.mkdir(parents=True, exist_ok=False)
            for index, (upload, safe_name) in enumerate(zip(files, prepared_names), 1):
                stored_name = f"{index:03d}-{safe_name}"
                destination = job_upload_dir / stored_name
                size = await _save_upload(
                    upload,
                    destination,
                    active_settings.max_upload_bytes,
                )
                uploads.append(
                    {
                        "filename": safe_name,
                        "stored_filename": stored_name,
                        "path": str(destination),
                        "size_bytes": size,
                    }
                )
            queueing.enqueue_indexing_job(job_id, uploads, active_settings)
        except HTTPException:
            shutil.rmtree(job_upload_dir, ignore_errors=True)
            raise
        except Exception as error:
            shutil.rmtree(job_upload_dir, ignore_errors=True)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Could not enqueue the indexing job: {error}",
            ) from error
        finally:
            for upload in files:
                await upload.close()

        receipts = [
            UploadReceipt(
                filename=str(item["filename"]), size_bytes=int(item["size_bytes"])
            )
            for item in uploads
        ]
        return JobCreated(
            job_id=job_id,
            files=receipts,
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
                queueing.fetch_job_snapshot(job_id, active_settings)
            )
        except queueing.JobNotFoundError as error:
            raise HTTPException(
                status_code=404, detail="Indexing job not found."
            ) from error

    @app.get(
        "/api/v1/indexing-jobs/{job_id}/events",
        tags=["indexing"],
    )
    async def stream_indexing_job(
        job_id: str,
        last_event_id: Annotated[str | None, Header(alias="Last-Event-ID")] = None,
    ) -> StreamingResponse:
        try:
            await asyncio.to_thread(
                queueing.fetch_job_snapshot, job_id, active_settings
            )
        except queueing.JobNotFoundError as error:
            raise HTTPException(
                status_code=404, detail="Indexing job not found."
            ) from error

        try:
            cursor = int(last_event_id) if last_event_id is not None else 0
        except ValueError as error:
            raise HTTPException(
                status_code=400, detail="Last-Event-ID must be an integer."
            ) from error

        async def events():
            nonlocal cursor
            idle_polls = 0
            while True:
                snapshot = await asyncio.to_thread(
                    queueing.fetch_job_snapshot,
                    job_id,
                    active_settings,
                )
                for event in snapshot["events"]:
                    event_id = int(event["id"])
                    if event_id <= cursor:
                        continue
                    cursor = event_id
                    idle_polls = 0
                    data = json.dumps(
                        event,
                        ensure_ascii=False,
                        separators=(",", ":"),
                    )
                    yield (
                        f"id: {event_id}\n"
                        "event: progress\n"
                        "retry: 2000\n"
                        f"data: {data}\n\n"
                    )
                if snapshot["status"] in _TERMINAL_STATUSES:
                    break
                idle_polls += 1
                if idle_polls >= 15:
                    idle_polls = 0
                    yield ": keep-alive\n\n"
                await asyncio.sleep(active_settings.sse_poll_seconds)

        return StreamingResponse(
            events(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",
            },
        )

    @app.get(
        "/api/v1/resolved-entities",
        tags=["graph"],
        response_class=Response,
        responses={
            200: {
                "description": "The entity-resolution manifest, verbatim.",
                "content": {"application/json": {}},
            },
            404: {"description": "Nothing has been indexed yet."},
        },
    )
    def get_resolved_entities() -> Response:
        # Served byte-for-byte rather than re-serialized: the manifest is already
        # JSON on disk, and clients own their own projection of it.
        try:
            payload = active_settings.entity_resolution_manifest.read_bytes()
        except FileNotFoundError as error:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="No entity-resolution manifest yet. Index at least one document first.",
            ) from error
        return Response(content=payload, media_type="application/json")

    @app.get(
        "/api/v1/entities/{entity_id}",
        response_model=EntityDetailResponse,
        tags=["graph"],
    )
    def get_entity(entity_id: str) -> EntityDetailResponse:
        try:
            detail = entities.build_entity_detail(entity_id, active_settings)
        except entities.EntityNotFoundError as error:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Entity not found.",
            ) from error
        return EntityDetailResponse.model_validate(detail)

    @app.get(
        "/api/v1/pages/{doc_id}/{page_number}",
        tags=["graph"],
        response_class=FileResponse,
        responses={
            200: {"content": {"image/png": {}}, "description": "The rendered page."},
            404: {"description": "No such page."},
        },
    )
    def get_page_image(doc_id: str, page_number: int) -> FileResponse:
        try:
            path = entities.page_image_path(doc_id, page_number, active_settings)
        except entities.PageImageNotFoundError as error:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Page image not found.",
            ) from error
        # Page scans never change once written — the doc_id is a content hash.
        return FileResponse(
            path,
            media_type="image/png",
            headers={"Cache-Control": "public, max-age=86400"},
        )

    @app.post(
        "/api/v1/questions",
        response_model=RagAnswer,
        tags=["questions"],
    )
    def ask_question(request: QuestionRequest) -> RagAnswer:
        try:
            if queueing.is_indexing_active(active_settings):
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="The corpus is currently being indexed. Retry when the job completes.",
                )
        except HTTPException:
            raise
        except Exception as error:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Could not inspect the indexing queue: {error}",
            ) from error

        from rag.pipeline import answer_question

        return answer_question(
            request.question,
            active_settings.vectorstore_dir,
            request.n_results,
        )

    return app


app = create_app()

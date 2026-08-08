from __future__ import annotations

import fakeredis

from backend import queueing
from backend.config import Settings


def test_rq_job_can_be_enqueued_and_read_back(tmp_path, monkeypatch) -> None:
    connection = fakeredis.FakeRedis()
    monkeypatch.setattr(queueing, "redis_connection", lambda redis_url: connection)
    settings = Settings(
        project_root=tmp_path,
        upload_dir=tmp_path / "uploads",
        output_dir=tmp_path / "output",
        redis_url="redis://test/0",
    )
    uploads = [
        {
            "filename": "lecture.pdf",
            "stored_filename": "001-lecture.pdf",
            "path": str(tmp_path / "uploads" / "job-1" / "001-lecture.pdf"),
            "size_bytes": 42,
        }
    ]

    job = queueing.enqueue_indexing_job("job-1", uploads, settings)
    snapshot = queueing.fetch_job_snapshot(job.id, settings)

    assert snapshot["job_id"] == "job-1"
    assert snapshot["status"] == "queued"
    assert snapshot["stage"] == "queued"
    assert snapshot["files"] == [{"filename": "lecture.pdf", "size_bytes": 42}]
    assert snapshot["events"][0]["id"] == 1
    assert queueing.is_indexing_active(settings) is True

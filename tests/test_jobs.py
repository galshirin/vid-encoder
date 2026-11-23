import asyncio

from fastapi.testclient import TestClient

from app import jobs as jobs_mod
from app.main import app


def _queue_job(job_id: str, status: str = "queued") -> dict:
    job = {
        "id": job_id,
        "status": status,
        "input_path": "/tmp/a.mov",
        "output_path": "/tmp/a.mp4",
        "codec": "hevc",
        "profile": "main",
        "preset": "speed",
        "resolution": {"mode": "original"},
        "created_at": "2026-01-01T00:00:00+00:00",
        "started_at": None,
        "finished_at": None,
        "progress": {},
        "probe": {},
        "error": None,
        "ffmpeg_cmd": ["ffmpeg"],
        "cancel_event": asyncio.Event(),
    }
    jobs_mod._jobs[job_id] = job
    jobs_mod._order.append(job_id)
    return job


def test_delete_queued_job_returns_and_drops_it():
    with TestClient(app) as client:
        assert client.post("/api/queue/pause").status_code == 200
        job_id = "queued-remove-me"
        _queue_job(job_id)
        try:
            res = client.delete(f"/api/jobs/{job_id}")
            assert res.status_code == 200
            assert res.json() == {"id": job_id, "removed": True}
            listed = client.get("/api/jobs").json()["jobs"]
            assert all(item["id"] != job_id for item in listed)
        finally:
            jobs_mod._jobs.pop(job_id, None)
            if job_id in jobs_mod._order:
                jobs_mod._order.remove(job_id)


def test_cancel_running_job_sets_flag_without_hanging():
    with TestClient(app) as client:
        assert client.post("/api/queue/pause").status_code == 200
        job_id = "running-cancel-me"
        job = _queue_job(job_id, status="running")
        try:
            res = client.delete(f"/api/jobs/{job_id}")
            assert res.status_code == 200
            assert res.json()["id"] == job_id
            assert job["cancel_event"].is_set()
        finally:
            jobs_mod._jobs.pop(job_id, None)
            if job_id in jobs_mod._order:
                jobs_mod._order.remove(job_id)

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


def test_refresh_loop_primitives_preserves_pause_flag():
    original_paused = jobs_mod._queue_paused
    original_event = jobs_mod._pause_event
    original_lock = jobs_mod._lock
    original_subscribers = jobs_mod._subscribers
    try:
        jobs_mod._queue_paused = True
        jobs_mod._subscribers = {object()}  # type: ignore[arg-type]
        jobs_mod._refresh_loop_primitives()
        assert jobs_mod._pause_event is not original_event
        assert jobs_mod._lock is not original_lock
        assert jobs_mod._subscribers == set()
        assert not jobs_mod._pause_event.is_set()

        jobs_mod._queue_paused = False
        jobs_mod._refresh_loop_primitives()
        assert jobs_mod._pause_event.is_set()
    finally:
        jobs_mod._queue_paused = original_paused
        jobs_mod._pause_event = original_event
        jobs_mod._lock = original_lock
        jobs_mod._subscribers = original_subscribers
        if original_paused:
            original_event.clear()
        else:
            original_event.set()


def test_start_worker_replaces_task_on_running_loop():
    async def _run() -> None:
        jobs_mod._queue_paused = False
        first = asyncio.create_task(jobs_mod._worker())
        jobs_mod._worker_task = first
        await asyncio.sleep(0)
        jobs_mod.start_worker()
        second = jobs_mod._worker_task
        assert second is not None
        assert second is not first
        assert not second.done()
        assert jobs_mod._pause_event.is_set()
        second.cancel()
        try:
            await second
        except asyncio.CancelledError:
            pass
        if not first.done():
            first.cancel()
            try:
                await first
            except asyncio.CancelledError:
                pass
        jobs_mod._worker_task = None

    asyncio.run(_run())

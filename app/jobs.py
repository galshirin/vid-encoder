from __future__ import annotations

import asyncio
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from app.encoders.probe import resolve_choice
from app.ffmpeg import (
    FFmpegError,
    build_ffmpeg_command,
    find_ffmpeg,
    parse_progress_fields,
    parse_progress_stream,
    probe,
)
from app.history import (
    append_record,
    collect_history_media,
    list_history,
    record_from_job,
    stat_size,
)
from app.models import JobCreate
from app.paths import PathError, validate_input_file, validate_output_file
from app.platform.detect import get_platform
from app.procutil import hidden_run_kwargs

_jobs: dict[str, dict[str, Any]] = {}
_order: list[str] = []
_lock = asyncio.Lock()
_subscribers: set[asyncio.Queue] = set()
_worker_task: Optional[asyncio.Task] = None
_queue_paused = False
_pause_event = asyncio.Event()
_pause_event.set()
_current_proc: Optional[asyncio.subprocess.Process] = None
_current_job_id: Optional[str] = None


def _refresh_loop_primitives() -> None:
    """Recreate sync primitives for the current event loop.

    Desktop rebind stops/starts uvicorn in-process. Module-level asyncio.Event /
    Lock objects (and a zombie worker Task) can then leave the queue worker dead
    while HTTP enqueue still works — jobs sit at status=queued forever.
    """
    global _lock, _pause_event, _subscribers
    _lock = asyncio.Lock()
    _pause_event = asyncio.Event()
    if _queue_paused:
        _pause_event.clear()
    else:
        _pause_event.set()
    # Old SSE subscriber queues belong to the previous loop; drop them.
    _subscribers = set()


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _public(job: dict[str, Any]) -> dict[str, Any]:
    queued = [jid for jid in _order if _jobs.get(jid, {}).get("status") == "queued"]
    position = None
    if job["status"] == "queued" and job["id"] in queued:
        position = queued.index(job["id"]) + 1
    payload = {k: v for k, v in job.items() if k != "cancel_event" and not str(k).startswith("_")}
    payload["queue_position"] = position
    return payload


async def _broadcast(payload: dict[str, Any]) -> None:
    stale: list[asyncio.Queue] = []
    for queue in list(_subscribers):
        try:
            queue.put_nowait(payload)
        except asyncio.QueueFull:
            stale.append(queue)
    for queue in stale:
        _subscribers.discard(queue)


def _snapshot_unlocked() -> dict[str, Any]:
    jobs = [_public(_jobs[jid]) for jid in _order if jid in _jobs]
    return {
        "type": "snapshot",
        "jobs": jobs,
        "paused": _queue_paused,
        "current_job_id": _current_job_id,
        "history": list_history(),
    }


async def snapshot() -> dict[str, Any]:
    async with _lock:
        return _snapshot_unlocked()


async def _stop_process(proc: asyncio.subprocess.Process) -> None:
    if proc.returncode is not None:
        return
    try:
        proc.terminate()
    except ProcessLookupError:
        return
    try:
        await asyncio.wait_for(proc.wait(), timeout=3)
        return
    except (asyncio.TimeoutError, ProcessLookupError):
        pass
    try:
        proc.kill()
    except ProcessLookupError:
        return
    try:
        await asyncio.wait_for(proc.wait(), timeout=2)
    except (asyncio.TimeoutError, ProcessLookupError):
        pass


def subscribe() -> asyncio.Queue:
    queue: asyncio.Queue = asyncio.Queue(maxsize=64)
    _subscribers.add(queue)
    return queue


def unsubscribe(queue: asyncio.Queue) -> None:
    _subscribers.discard(queue)


async def set_paused(paused: bool) -> None:
    global _queue_paused
    async with _lock:
        _queue_paused = paused
        if paused:
            _pause_event.clear()
        else:
            _pause_event.set()
    await _broadcast(await snapshot())


def is_paused() -> bool:
    return _queue_paused


def has_running_job() -> bool:
    if _current_job_id:
        current = _jobs.get(_current_job_id)
        if current and current.get("status") == "running":
            return True
    return any(job.get("status") == "running" for job in _jobs.values())


async def enqueue(body: JobCreate) -> dict[str, Any]:
    ffmpeg_bin = find_ffmpeg()
    if not ffmpeg_bin:
        raise FFmpegError(get_platform().ffmpeg_install_hint())

    if body.resolution.mode == "pixels" and not body.resolution.max_width and not body.resolution.max_height:
        raise PathError("Set a max width and/or max height")
    if body.resolution.mode == "factor" and not body.resolution.scale_factor:
        raise PathError("Set a scale factor")

    input_path = validate_input_file(body.input_path)
    output_path = validate_output_file(body.output_path, str(input_path))
    if input_path.resolve() == output_path.resolve():
        raise PathError("Output file cannot be the same as the input file")

    choice = resolve_choice(body.codec, ffmpeg_bin=ffmpeg_bin)
    info = probe(str(input_path))
    cmd = build_ffmpeg_command(
        input_path=str(input_path),
        output_path=str(output_path),
        codec=choice.id,
        profile=body.profile,
        preset=body.preset,
        resolution_mode=body.resolution.mode,
        max_width=body.resolution.max_width,
        max_height=body.resolution.max_height,
        scale_factor=body.resolution.scale_factor,
        ffmpeg_bin=ffmpeg_bin,
    )

    job_id = uuid.uuid4().hex[:10]
    job = {
        "id": job_id,
        "status": "queued",
        "input_path": str(input_path),
        "output_path": str(output_path),
        "codec": choice.id,
        "codec_label": choice.label,
        "encoder_family": choice.family,
        "profile": cmd[cmd.index("-profile:v") + 1] if "-profile:v" in cmd else (body.profile or ""),
        "preset": body.preset,
        "resolution": body.resolution.model_dump(),
        "created_at": _now(),
        "started_at": None,
        "finished_at": None,
        "progress": {"percent": 0, "out_time": None, "speed": None, "fps": None},
        "probe": info,
        "error": None,
        "ffmpeg_cmd": cmd,
        "input_size_bytes": None,
        "output_size_bytes": None,
        "cancel_event": asyncio.Event(),
    }
    async with _lock:
        _jobs[job_id] = job
        _order.append(job_id)
    await _broadcast(await snapshot())
    return _public(job)


async def remove_or_cancel(job_id: str) -> dict[str, Any]:
    global _current_proc
    async with _lock:
        job = _jobs.get(job_id)
        if not job:
            raise KeyError(job_id)
        status = job["status"]
        if status == "running":
            job["cancel_event"].set()
            proc = _current_proc
        else:
            if job_id in _order:
                _order.remove(job_id)
            _jobs.pop(job_id, None)
            proc = None

    if status == "running" and proc is not None:
        await _stop_process(proc)
    await _broadcast(await snapshot())
    if status == "running":
        return _public(job)
    return {"id": job_id, "removed": True}


async def clear_finished() -> None:
    async with _lock:
        keep = []
        for job_id in _order:
            job = _jobs.get(job_id)
            if not job:
                continue
            if job["status"] in {"done", "failed", "cancelled"}:
                _jobs.pop(job_id, None)
            else:
                keep.append(job_id)
        _order[:] = keep
    await _broadcast(await snapshot())


async def _run_job(job: dict[str, Any]) -> None:
    global _current_proc, _current_job_id
    cmd = job["ffmpeg_cmd"]
    duration = (job.get("probe") or {}).get("duration")
    output_path = Path(job["output_path"])
    cancelled = False
    stderr_tail: list[str] = []

    job["status"] = "running"
    job["started_at"] = _now()
    job["_t0"] = time.monotonic()
    job["input_size_bytes"] = stat_size(job["input_path"])
    if job["input_size_bytes"] is None:
        job["input_size_bytes"] = (job.get("probe") or {}).get("size_bytes") or 0
    job["error"] = None
    _current_job_id = job["id"]
    await _broadcast(await snapshot())

    if job["cancel_event"].is_set():
        job["status"] = "cancelled"
        job["error"] = "Cancelled"
        job["finished_at"] = _now()
        _current_job_id = None
        _archive_terminal(job)
        await _broadcast(await snapshot())
        return

    try:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            **hidden_run_kwargs(),
        )
    except OSError as exc:
        job["status"] = "failed"
        job["error"] = f"Could not start ffmpeg: {exc}"
        job["finished_at"] = _now()
        _current_job_id = None
        _archive_terminal(job)
        await _broadcast(await snapshot())
        return

    _current_proc = proc
    if job["cancel_event"].is_set():
        await _stop_process(proc)

    async def read_stdout() -> None:
        assert proc.stdout is not None
        leftover = ""
        while True:
            chunk = await proc.stdout.read(2048)
            if not chunk:
                break
            leftover += chunk.decode("utf-8", errors="replace")
            *complete, leftover = leftover.split("\n")
            text = "\n".join(complete) + ("\n" if complete else "")
            for fields in parse_progress_stream(text):
                update = parse_progress_fields(fields, duration)
                job["progress"] = {
                    "percent": None if update.percent is None else round(update.percent, 1),
                    "out_time": update.out_time,
                    "speed": update.speed,
                    "fps": update.fps,
                    "frame": update.frame,
                }
                await _broadcast(
                    {
                        "type": "progress",
                        "job_id": job["id"],
                        "progress": job["progress"],
                        "status": job["status"],
                    }
                )

    async def read_stderr() -> None:
        assert proc.stderr is not None
        while True:
            line = await proc.stderr.readline()
            if not line:
                break
            text = line.decode("utf-8", errors="replace").rstrip()
            if text:
                stderr_tail.append(text)
                if len(stderr_tail) > 40:
                    del stderr_tail[0:10]

    stdout_task = asyncio.create_task(read_stdout())
    stderr_task = asyncio.create_task(read_stderr())
    try:
        returncode = await proc.wait()
    except asyncio.CancelledError:
        cancelled = True
        if proc.returncode is None:
            proc.terminate()
            try:
                await asyncio.wait_for(proc.wait(), timeout=3)
            except (asyncio.TimeoutError, ProcessLookupError):
                proc.kill()
        job["status"] = "cancelled"
        job["error"] = "Cancelled"
        job["finished_at"] = _now()
        _cleanup_partial(output_path)
        _archive_terminal(job)
        raise
    finally:
        await asyncio.gather(stdout_task, stderr_task, return_exceptions=True)
        _current_proc = None
        _current_job_id = None

    if job["cancel_event"].is_set() or cancelled:
        job["status"] = "cancelled"
        job["error"] = "Cancelled"
        job["finished_at"] = _now()
        _cleanup_partial(output_path)
        _archive_terminal(job)
        await _broadcast(await snapshot())
        return

    if returncode != 0:
        job["status"] = "failed"
        err = "\n".join(stderr_tail[-12:]) or f"ffmpeg exited with code {returncode}"
        job["error"] = err.strip()
        job["finished_at"] = _now()
        _cleanup_partial(output_path)
        _archive_terminal(job)
        await _broadcast(await snapshot())
        return

    job["status"] = "done"
    job["progress"] = {
        "percent": 100,
        "out_time": job["progress"].get("out_time"),
        "speed": job["progress"].get("speed"),
        "fps": job["progress"].get("fps"),
        "frame": job["progress"].get("frame"),
    }
    job["finished_at"] = _now()
    _archive_terminal(job)
    await _broadcast(await snapshot())


def _cleanup_partial(output_path: Path) -> None:
    try:
        if output_path.exists() and output_path.is_file():
            output_path.unlink()
    except OSError:
        pass


def _drop_from_queue(job_id: str) -> None:
    if job_id in _order:
        _order.remove(job_id)
    _jobs.pop(job_id, None)


def _archive_terminal(job: dict[str, Any]) -> None:
    output_path = Path(job.get("output_path") or "")
    status = job.get("status")
    if status == "done":
        job["output_size_bytes"] = stat_size(str(output_path)) or 0
    else:
        job["output_size_bytes"] = 0
    elapsed = None
    t0 = job.get("_t0")
    if t0 is not None:
        elapsed = max(0.0, time.monotonic() - t0)
    media = collect_history_media(job)
    record = record_from_job(
        job,
        input_size_bytes=job.get("input_size_bytes"),
        output_size_bytes=job.get("output_size_bytes"),
        elapsed=elapsed,
        **media,
    )
    append_record(record)
    _drop_from_queue(job["id"])


async def _worker() -> None:
    while True:
        await _pause_event.wait()
        async with _lock:
            next_id = None
            for job_id in _order:
                job = _jobs.get(job_id)
                if job and job["status"] == "queued":
                    next_id = job_id
                    break
            job = _jobs.get(next_id) if next_id else None
        if not job:
            await asyncio.sleep(0.25)
            continue
        try:
            await _run_job(job)
        except Exception as exc:  # noqa: BLE001
            if job.get("id") in _jobs:
                job["status"] = "failed"
                job["error"] = str(exc)
                job["finished_at"] = _now()
                _archive_terminal(job)
                await _broadcast(await snapshot())


async def notify_snapshot() -> None:
    await _broadcast(await snapshot())


def start_worker() -> None:
    """Ensure a live queue worker on the current event loop (idempotent per loop)."""
    global _worker_task
    _refresh_loop_primitives()
    old = _worker_task
    if old is not None and not old.done():
        old.cancel()
    _worker_task = asyncio.create_task(_worker())



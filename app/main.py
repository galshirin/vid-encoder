from __future__ import annotations

import asyncio
import json
from typing import Any, Optional

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from app.ffmpeg import (
    FFmpegError,
    build_ffmpeg_command,
    command_display,
    default_output_path,
    find_ffmpeg,
    probe,
    runtime_status,
)
from app.duration import probe_files
from app.history import clear_history, delete_record, list_history
from app.jobs import (
    clear_finished,
    enqueue,
    has_running_job,
    is_paused,
    notify_snapshot,
    remove_or_cancel,
    set_paused,
    snapshot,
    start_worker,
    subscribe,
    unsubscribe,
)
from app.models import DurationRequest, JobCreate, PathBody, PickSaveBody, SettingsUpdate
from app.net import (
    access_token,
    binds_lan,
    configured_lan,
    configured_port,
    freeze_listen_config,
    listen_host,
    listen_port,
    predicted_listen,
    public_urls,
    restart_required,
)
from app.paths import (
    PathError,
    list_dir,
    pick_folder,
    pick_open_file,
    pick_save_file,
    shortcuts,
    validate_input_file,
    validate_output_file,
)
from app.resources import static_dir
from app.runtime_server import is_rebinding, rebind_supported, schedule_rebind
from app.settings import load_settings, save_settings

STATIC_DIR = static_dir()

@asynccontextmanager
async def lifespan(_app: FastAPI):
    freeze_listen_config()
    start_worker()
    yield


app = FastAPI(title="Vid Encoder", docs_url=None, redoc_url=None, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")


def _provided_token(request: Request) -> str:
    header = (request.headers.get("x-vid-encoder-token") or "").strip()
    if header:
        return header
    auth = request.headers.get("authorization") or ""
    if auth.lower().startswith("bearer "):
        return auth.split(" ", 1)[1].strip()
    return (request.query_params.get("token") or "").strip()


@app.middleware("http")
async def optional_token_gate(request: Request, call_next):
    expected = access_token()
    if not expected:
        return await call_next(request)
    if _provided_token(request) != expected:
        return JSONResponse({"detail": "Unauthorized"}, status_code=401)
    return await call_next(request)


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/status")
async def status() -> dict[str, Any]:
    payload = runtime_status()
    payload["paused"] = is_paused()
    payload["shortcuts"] = shortcuts()
    payload["bind"] = {"host": listen_host(), "port": listen_port()}
    payload["settings"] = {
        "lan": configured_lan(),
        "port": configured_port(),
    }
    payload["urls"] = public_urls()
    payload["lan_active"] = binds_lan()
    payload["restart_required"] = restart_required()
    payload["rebind_supported"] = rebind_supported()
    payload["rebinding"] = is_rebinding()
    payload["auth_required"] = bool(access_token())
    return payload


@app.get("/api/settings")
async def get_settings() -> dict[str, Any]:
    return {
        "settings": load_settings(),
        "bind": {"host": listen_host(), "port": listen_port()},
        "restart_required": restart_required(),
        "rebind_supported": rebind_supported(),
        "rebinding": is_rebinding(),
    }


@app.put("/api/settings")
async def put_settings(body: SettingsUpdate) -> dict[str, Any]:
    if body.lan is None and body.port is None:
        raise HTTPException(status_code=400, detail="Provide lan and/or port")
    if is_rebinding():
        raise HTTPException(status_code=409, detail="Network settings are already being applied")

    current = load_settings()
    next_lan = bool(current["lan"] if body.lan is None else body.lan)
    next_port = int(current["port"] if body.port is None else body.port)
    next_host, next_bind_port = predicted_listen(next_lan, next_port)
    needs_rebind = next_host != listen_host() or next_bind_port != listen_port()
    if needs_rebind and has_running_job():
        raise HTTPException(
            status_code=409,
            detail="Can't change network settings while a job is running",
        )

    saved = save_settings(lan=next_lan, port=next_port)
    rebinding = False
    if needs_rebind and rebind_supported():
        schedule_rebind()
        rebinding = True
    return {
        "settings": saved,
        "bind": {"host": listen_host(), "port": listen_port()},
        "restart_required": needs_rebind and not rebinding,
        "rebind_supported": rebind_supported(),
        "rebinding": rebinding,
    }


@app.post("/api/probe")
async def probe_path(body: PathBody) -> dict[str, Any]:
    try:
        path = validate_input_file(body.path)
        info = probe(str(path))
    except (PathError, FFmpegError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "input_path": str(path),
        "probe": info,
        "suggested_output": default_output_path(str(path)),
    }


@app.post("/api/preview")
async def preview(body: JobCreate) -> dict[str, Any]:
    try:
        input_path = validate_input_file(body.input_path)
        output_path = validate_output_file(body.output_path, str(input_path))
        cmd = build_ffmpeg_command(
            input_path=str(input_path),
            output_path=str(output_path),
            codec=body.codec,
            profile=body.profile,
            preset=body.preset,
            resolution_mode=body.resolution.mode,
            max_width=body.resolution.max_width,
            max_height=body.resolution.max_height,
            scale_factor=body.resolution.scale_factor,
            ffmpeg_bin=find_ffmpeg() or "ffmpeg",
        )
    except (PathError, FFmpegError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {
        "output_path": str(output_path),
        "cmd": cmd,
        "cmd_str": command_display(cmd),
    }


@app.get("/api/browse")
async def browse(
    path: str = Query(default=""),
    videos_only: bool = Query(default=False),
) -> dict[str, Any]:
    try:
        return list_dir(path, videos_only=videos_only)
    except PathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@app.post("/api/browse/durations")
async def browse_durations(body: DurationRequest) -> dict[str, Any]:
    items = await probe_files([item.model_dump() for item in body.files])
    return {"items": items}


@app.post("/api/pick-file")
async def api_pick_file() -> dict[str, str]:
    try:
        path = pick_open_file()
    except PathError as exc:
        _raise_picker(exc)
    return {"path": path}


@app.post("/api/pick-save")
async def api_pick_save(body: Optional[PickSaveBody] = None) -> dict[str, str]:
    default_name = (body.default_name if body else None) or "video_encoded.mp4"
    try:
        path = pick_save_file(default_name)
    except PathError as exc:
        _raise_picker(exc)
    return {"path": path}


@app.post("/api/pick-folder")
async def api_pick_folder() -> dict[str, str]:
    try:
        path = pick_folder()
    except PathError as exc:
        _raise_picker(exc)
    return {"path": path}


@app.post("/api/validate-output")
async def api_validate_output(body: PathBody) -> dict[str, Any]:
    try:
        out = validate_output_file(body.path)
    except PathError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return {"output_path": str(out), "exists": out.exists()}


@app.get("/api/jobs")
async def api_jobs() -> dict[str, Any]:
    return await snapshot()


@app.post("/api/jobs")
async def api_enqueue(body: JobCreate) -> dict[str, Any]:
    try:
        job = await enqueue(body)
    except (PathError, FFmpegError) as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return job


@app.delete("/api/jobs/{job_id}")
async def api_delete_job(job_id: str) -> dict[str, Any]:
    try:
        return await remove_or_cancel(job_id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Job not found") from None


@app.post("/api/queue/pause")
async def api_pause() -> dict[str, Any]:
    await set_paused(True)
    return {"paused": True}


@app.post("/api/queue/resume")
async def api_resume() -> dict[str, Any]:
    await set_paused(False)
    return {"paused": False}


@app.post("/api/queue/clear-finished")
async def api_clear_finished() -> dict[str, str]:
    await clear_finished()
    return {"ok": "cleared"}


@app.get("/api/history")
async def api_history() -> dict[str, Any]:
    return {"items": list_history()}


@app.delete("/api/history/{item_id}")
async def api_delete_history_item(item_id: str) -> dict[str, Any]:
    if not delete_record(item_id):
        raise HTTPException(status_code=404, detail="History item not found")
    await notify_snapshot()
    return {"id": item_id, "removed": True}


@app.delete("/api/history")
async def api_clear_history() -> dict[str, str]:
    clear_history()
    await notify_snapshot()
    return {"ok": "cleared"}


@app.get("/api/events")
async def api_events() -> StreamingResponse:
    queue = subscribe()

    async def generate():
        try:
            yield f"data: {json.dumps(await snapshot())}\n\n"
            while True:
                try:
                    payload = await asyncio.wait_for(queue.get(), timeout=15)
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
                    continue
                yield f"data: {json.dumps(payload)}\n\n"
        finally:
            unsubscribe(queue)

    return StreamingResponse(
        generate(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


def _raise_picker(exc: PathError) -> None:
    message = str(exc)
    if message == "cancelled":
        raise HTTPException(status_code=409, detail="cancelled") from exc
    raise HTTPException(status_code=400, detail=message) from exc

from __future__ import annotations

import json
import os
import threading
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

_lock = threading.Lock()

HISTORY_STATUSES = ("success", "failed", "cancelled")
_JOB_STATUS_MAP = {
    "done": "success",
    "success": "success",
    "failed": "failed",
    "cancelled": "cancelled",
}


def data_dir() -> Path:
    override = os.environ.get("VID_ENCODER_DATA_DIR")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".vid-encoder"


def history_path() -> Path:
    return data_dir() / "history.json"


def format_bytes(n: Optional[int]) -> str:
    if n is None:
        return "—"
    try:
        value = int(n)
    except (TypeError, ValueError):
        return "—"
    if value < 0:
        value = 0
    units = ("B", "KB", "MB", "GB", "TB")
    size = float(value)
    unit = 0
    while size >= 1024 and unit < len(units) - 1:
        size /= 1024
        unit += 1
    if unit == 0:
        return f"{int(size)} B"
    digits = 0 if size >= 10 else 1
    return f"{size:.{digits}f} {units[unit]}"


def format_elapsed(seconds: Optional[float]) -> str:
    if seconds is None:
        return "—"
    try:
        total = int(round(float(seconds)))
    except (TypeError, ValueError):
        return "—"
    if total < 0:
        total = 0
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}h {minutes}m {secs}s"
    if minutes:
        return f"{minutes}m {secs}s"
    return f"{secs}s"


def stat_size(path: Optional[str]) -> Optional[int]:
    if not path:
        return None
    try:
        file_path = Path(path)
        if file_path.is_file():
            return int(file_path.stat().st_size)
    except OSError:
        return None
    return None


def elapsed_seconds(started_at: Optional[str], finished_at: Optional[str]) -> Optional[float]:
    if not started_at or not finished_at:
        return None
    try:
        start = datetime.fromisoformat(started_at)
        end = datetime.fromisoformat(finished_at)
    except ValueError:
        return None
    return max(0.0, (end - start).total_seconds())


def _file_name(path: Optional[str]) -> str:
    if not path:
        return ""
    return Path(path).name


def record_from_job(
    job: dict[str, Any],
    *,
    input_size_bytes: Optional[int] = None,
    output_size_bytes: Optional[int] = None,
    elapsed: Optional[float] = None,
) -> dict[str, Any]:
    raw_status = job.get("status") or "failed"
    status = _JOB_STATUS_MAP.get(raw_status, "failed")
    started = job.get("started_at")
    finished = job.get("finished_at")
    if elapsed is None:
        elapsed = elapsed_seconds(started, finished)
    in_bytes = input_size_bytes
    if in_bytes is None:
        in_bytes = job.get("input_size_bytes")
    if in_bytes is None:
        in_bytes = (job.get("probe") or {}).get("size_bytes")
    in_bytes = int(in_bytes or 0)

    if status != "success":
        out_bytes = 0
    else:
        out_bytes = output_size_bytes
        if out_bytes is None:
            out_bytes = job.get("output_size_bytes")
        out_bytes = int(out_bytes or 0)

    input_path = job.get("input_path") or ""
    output_path = job.get("output_path") or ""
    return {
        "id": job.get("id"),
        "input_path": input_path,
        "input_name": _file_name(input_path),
        "output_path": output_path,
        "output_name": _file_name(output_path),
        "codec": job.get("codec"),
        "preset": job.get("preset"),
        "profile": job.get("profile"),
        "resolution": job.get("resolution") or {"mode": "original"},
        "status": status,
        "error": job.get("error") if status != "success" else None,
        "input_size_bytes": int(in_bytes or 0),
        "input_size_label": format_bytes(int(in_bytes or 0)),
        "output_size_bytes": int(out_bytes or 0),
        "output_size_label": format_bytes(int(out_bytes or 0)),
        "elapsed_seconds": None if elapsed is None else round(float(elapsed), 3),
        "elapsed_label": format_elapsed(elapsed),
        "started_at": started,
        "finished_at": finished,
    }


def _read_unlocked() -> list[dict[str, Any]]:
    path = history_path()
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    if not isinstance(data, list):
        return []
    return data


def _write_unlocked(items: list[dict[str, Any]]) -> None:
    path = history_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(items, indent=2), encoding="utf-8")
    tmp.replace(path)


def list_history() -> list[dict[str, Any]]:
    with _lock:
        return list(_read_unlocked())


def append_record(record: dict[str, Any]) -> dict[str, Any]:
    with _lock:
        items = _read_unlocked()
        record_id = record.get("id")
        if record_id:
            items = [item for item in items if item.get("id") != record_id]
        items.insert(0, record)
        _write_unlocked(items)
    return record


def delete_record(record_id: str) -> bool:
    with _lock:
        items = _read_unlocked()
        kept = [item for item in items if item.get("id") != record_id]
        if len(kept) == len(items):
            return False
        _write_unlocked(kept)
        return True


def clear_history() -> None:
    with _lock:
        _write_unlocked([])

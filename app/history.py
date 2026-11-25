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


def file_birthtime(path: Optional[str]) -> Optional[float]:
    if not path:
        return None
    try:
        st = Path(path).stat()
    except OSError:
        return None
    raw = getattr(st, "st_birthtime", None)
    if raw not in (None, 0):
        try:
            return float(raw)
        except (TypeError, ValueError):
            return None
    return None


def format_created_ts(ts: Optional[float]) -> str:
    if ts is None:
        return "—"
    try:
        dt = datetime.fromtimestamp(float(ts))
    except (OSError, OverflowError, TypeError, ValueError):
        return "—"
    return dt.strftime("%Y-%m-%d %H:%M")


def format_iso_short(iso: Optional[str]) -> str:
    if not iso:
        return "—"
    try:
        dt = datetime.fromisoformat(iso)
        if dt.tzinfo is not None:
            dt = dt.astimezone()
        return dt.strftime("%Y-%m-%d %H:%M")
    except ValueError:
        text = str(iso).replace("T", " ")
        return text[:16] if text else "—"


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


def collect_history_media(job: dict[str, Any]) -> dict[str, Any]:
    """Probe output after success; use input duration when there is no output."""
    from app.duration import probe_media

    raw_status = job.get("status") or "failed"
    status = _JOB_STATUS_MAP.get(raw_status, "failed")
    input_path = job.get("input_path") or ""
    output_path = job.get("output_path") or ""
    if status == "success" and output_path:
        media = probe_media(output_path, timeout=8)
        return {
            "length_seconds": media.get("duration"),
            "output_width": media.get("width"),
            "output_height": media.get("height"),
            "output_bit_rate": media.get("bit_rate"),
            "output_created_ts": file_birthtime(output_path),
        }
    probe = job.get("probe") or {}
    duration = probe.get("duration")
    if duration is None and input_path:
        media = probe_media(input_path, timeout=8)
        duration = media.get("duration")
    return {
        "length_seconds": duration,
        "output_width": None,
        "output_height": None,
        "output_bit_rate": None,
        "output_created_ts": None,
    }


def _media_display_fields(
    *,
    length_seconds: Optional[float] = None,
    output_width: Optional[int] = None,
    output_height: Optional[int] = None,
    output_bit_rate: Optional[int] = None,
    output_created_ts: Optional[float] = None,
    finished_at: Optional[str] = None,
) -> dict[str, Any]:
    from app.duration import bitrate_label, length_label, resolution_label

    created_label = format_created_ts(output_created_ts)
    if created_label == "—":
        created_label = format_iso_short(finished_at)
    return {
        "length_seconds": length_seconds,
        "length_label": length_label(length_seconds),
        "output_width": output_width,
        "output_height": output_height,
        "output_resolution_label": resolution_label(output_width, output_height),
        "output_bit_rate": output_bit_rate,
        "output_bitrate_label": bitrate_label(output_bit_rate),
        "output_created_ts": output_created_ts,
        "created_label": created_label,
    }


def record_from_job(
    job: dict[str, Any],
    *,
    input_size_bytes: Optional[int] = None,
    output_size_bytes: Optional[int] = None,
    elapsed: Optional[float] = None,
    length_seconds: Optional[float] = None,
    output_width: Optional[int] = None,
    output_height: Optional[int] = None,
    output_bit_rate: Optional[int] = None,
    output_created_ts: Optional[float] = None,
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
    media = _media_display_fields(
        length_seconds=length_seconds,
        output_width=output_width,
        output_height=output_height,
        output_bit_rate=output_bit_rate,
        output_created_ts=output_created_ts,
        finished_at=finished,
    )
    return {
        "id": job.get("id"),
        "input_path": input_path,
        "input_name": _file_name(input_path),
        "output_path": output_path,
        "output_name": _file_name(output_path),
        "codec": job.get("codec"),
        "codec_label": job.get("codec_label"),
        "encoder_family": job.get("encoder_family"),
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
        **media,
    }


def public_history_item(item: dict[str, Any]) -> dict[str, Any]:
    """Fill missing labels for old records without rewriting the file."""
    out = dict(item)
    out.setdefault("length_label", "—")
    out.setdefault("output_resolution_label", "—")
    out.setdefault("output_bitrate_label", "—")
    if not out.get("created_label"):
        if out.get("output_created_ts") is not None:
            out["created_label"] = format_created_ts(out.get("output_created_ts"))
        else:
            out["created_label"] = format_iso_short(out.get("finished_at"))
    return out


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
        return [public_history_item(item) for item in _read_unlocked()]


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

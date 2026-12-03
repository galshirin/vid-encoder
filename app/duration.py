from __future__ import annotations

import asyncio
import json
import math
import subprocess
import threading
from pathlib import Path
from typing import Any, Iterable, Optional

from app.ffmpeg import find_ffprobe, format_duration
from app.history import data_dir
from app.paths import PathError, ensure_allowed, is_media_suffix, normalize_absolute
from app.procutil import run as run_hidden

_lock = threading.Lock()
_cache: dict[str, dict[str, Any]] = {}
_loaded = False
MAX_CACHE = 4000
PROBE_TIMEOUT = 2.5
PROBE_CONCURRENCY = 10
DURATION_OVERSCAN = 30
MAX_DURATION_BATCH = 64
CACHE_MEDIA_FIELDS = ("duration", "width", "height", "bit_rate")
BROWSE_COLUMNS = ("Name", "Created", "Size", "Length", "Resolution", "Bitrate")


def visible_probe_window(
    total_rows: int,
    first_visible: int,
    last_visible: int,
    overscan: int = DURATION_OVERSCAN,
) -> tuple[int, int]:
    """Inclusive-start, exclusive-end row window around the viewport plus overscan."""
    if total_rows <= 0:
        return 0, 0
    if first_visible < 0 or last_visible < 0:
        return 0, min(total_rows, overscan)
    if last_visible < first_visible:
        first_visible, last_visible = last_visible, first_visible
    start = max(0, int(first_visible) - int(overscan))
    end = min(int(total_rows), int(last_visible) + 1 + int(overscan))
    return start, end


def cache_path() -> Path:
    return data_dir() / "duration-cache.json"


def cache_key(path: str, size: Optional[int], mtime: Optional[float]) -> str:
    size_part = "" if size is None else str(int(size))
    mtime_part = "" if mtime is None else f"{float(mtime):.3f}"
    return f"{path}|{size_part}|{mtime_part}"


def cache_record_complete(record: Optional[dict[str, Any]]) -> bool:
    if not isinstance(record, dict):
        return False
    return all(field in record for field in CACHE_MEDIA_FIELDS)


def length_label(seconds: Optional[float]) -> str:
    if seconds is None:
        return "—"
    try:
        value = float(seconds)
    except (TypeError, ValueError):
        return "—"
    if value < 0 or math.isnan(value):
        return "—"
    return format_duration(value)


def resolution_label(width: Optional[int], height: Optional[int]) -> str:
    try:
        w = int(width) if width is not None else 0
        h = int(height) if height is not None else 0
    except (TypeError, ValueError):
        return "—"
    if w <= 0 or h <= 0:
        return "—"
    return f"{w}×{h}"


def bitrate_label(bps: Optional[float]) -> str:
    if bps is None:
        return "—"
    try:
        value = float(bps)
    except (TypeError, ValueError):
        return "—"
    if value <= 0 or math.isnan(value) or math.isinf(value):
        return "—"
    if value >= 1_000_000:
        mbps = value / 1_000_000
        text = f"{mbps:.1f}".rstrip("0").rstrip(".")
        return f"{text} Mbps"
    kbps = value / 1000
    text = f"{kbps:.1f}".rstrip("0").rstrip(".")
    return f"{text} kbps"


def _load_unlocked() -> None:
    global _loaded
    if _loaded:
        return
    path = cache_path()
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                _cache.update({str(k): v for k, v in data.items() if isinstance(v, dict)})
        except (OSError, json.JSONDecodeError):
            pass
    _loaded = True


def _save_unlocked() -> None:
    path = cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if len(_cache) > MAX_CACHE:
        # Keep the most recently used keys (values store "used").
        ranked = sorted(_cache.items(), key=lambda item: item[1].get("used", 0), reverse=True)
        keep = dict(ranked[: MAX_CACHE // 2])
        _cache.clear()
        _cache.update(keep)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(_cache), encoding="utf-8")
    tmp.replace(path)


def cache_get(path: str, size: Optional[int], mtime: Optional[float]) -> Optional[dict[str, Any]]:
    with _lock:
        _load_unlocked()
        hit = _cache.get(cache_key(path, size, mtime))
        if hit is None:
            return None
        hit["used"] = hit.get("used", 0) + 1
        return dict(hit)


def cache_set(
    path: str,
    size: Optional[int],
    mtime: Optional[float],
    duration: Optional[float],
    *,
    width: Optional[int] = None,
    height: Optional[int] = None,
    bit_rate: Optional[int] = None,
    persist: bool = True,
) -> dict[str, Any]:
    record = {
        "duration": duration,
        "width": width,
        "height": height,
        "bit_rate": bit_rate,
        "used": 1,
    }
    with _lock:
        _load_unlocked()
        _cache[cache_key(path, size, mtime)] = record
        if persist:
            _save_unlocked()
    return dict(record)


def cache_persist() -> None:
    with _lock:
        _load_unlocked()
        _save_unlocked()


def parse_ffprobe_duration(stdout: str) -> Optional[float]:
    text = (stdout or "").strip()
    if not text or text.upper() == "N/A":
        return None
    try:
        value = float(text.splitlines()[0].strip())
    except (TypeError, ValueError):
        return None
    if value < 0 or math.isnan(value) or math.isinf(value):
        return None
    return value


def _optional_float(value: Any) -> Optional[float]:
    if value in (None, "", "N/A", "n/a"):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if number < 0 or math.isnan(number) or math.isinf(number):
        return None
    return number


def _optional_int(value: Any) -> Optional[int]:
    number = _optional_float(value)
    if number is None or number <= 0:
        return None
    return int(number)


def parse_ffprobe_media(stdout: str) -> dict[str, Any]:
    empty = {"duration": None, "width": None, "height": None, "bit_rate": None}
    text = (stdout or "").strip()
    if not text:
        return dict(empty)
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return {**empty, "duration": parse_ffprobe_duration(text)}
    if not isinstance(data, dict):
        return dict(empty)
    fmt = data.get("format") if isinstance(data.get("format"), dict) else {}
    streams = data.get("streams") if isinstance(data.get("streams"), list) else []
    video = next(
        (stream for stream in streams if isinstance(stream, dict) and stream.get("codec_type") == "video"),
        {},
    )
    duration = _optional_float(fmt.get("duration"))
    if duration is None:
        duration = _optional_float(video.get("duration"))
    bit_rate = _optional_int(fmt.get("bit_rate"))
    if bit_rate is None:
        bit_rate = _optional_int(video.get("bit_rate"))
    return {
        "duration": duration,
        "width": _optional_int(video.get("width")),
        "height": _optional_int(video.get("height")),
        "bit_rate": bit_rate,
    }


def probe_media(path: str, timeout: float = PROBE_TIMEOUT) -> dict[str, Any]:
    binary = find_ffprobe()
    if not binary:
        return {"duration": None, "width": None, "height": None, "bit_rate": None}
    try:
        result = run_hidden(
            [
                binary,
                "-v",
                "error",
                "-hide_banner",
                "-show_entries",
                "format=duration,bit_rate:stream=width,height,bit_rate,codec_type",
                "-of",
                "json",
                path,
            ],
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return {"duration": None, "width": None, "height": None, "bit_rate": None}
    if result.returncode != 0:
        return {"duration": None, "width": None, "height": None, "bit_rate": None}
    return parse_ffprobe_media(result.stdout)


def _result(
    path: str,
    duration: Optional[float] = None,
    width: Optional[int] = None,
    height: Optional[int] = None,
    bit_rate: Optional[int] = None,
) -> dict[str, Any]:
    return {
        "path": path,
        "duration": duration,
        "duration_label": length_label(duration),
        "width": width,
        "height": height,
        "resolution_label": resolution_label(width, height),
        "bit_rate": bit_rate,
        "bitrate_label": bitrate_label(bit_rate),
    }


def lookup_or_probe(path: str, size: Optional[int] = None, mtime: Optional[float] = None) -> dict[str, Any]:
    file_path = ensure_allowed(normalize_absolute(path))
    if not file_path.is_file():
        raise PathError(f"Not a file: {file_path}")
    if not is_media_suffix(file_path.suffix):
        return _result(str(file_path))
    cached = cache_get(str(file_path), size, mtime)
    if cache_record_complete(cached):
        return _result(
            str(file_path),
            cached.get("duration"),
            cached.get("width"),
            cached.get("height"),
            cached.get("bit_rate"),
        )
    media = probe_media(str(file_path))
    if (
        media.get("duration") is None
        and media.get("width") is None
        and media.get("height") is None
        and media.get("bit_rate") is None
        and not find_ffprobe()
    ):
        return _result(str(file_path))
    cache_set(
        str(file_path),
        size,
        mtime,
        media.get("duration"),
        width=media.get("width"),
        height=media.get("height"),
        bit_rate=media.get("bit_rate"),
        persist=False,
    )
    return _result(
        str(file_path),
        media.get("duration"),
        media.get("width"),
        media.get("height"),
        media.get("bit_rate"),
    )


async def probe_files(files: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    sem = asyncio.Semaphore(PROBE_CONCURRENCY)

    async def one(item: dict[str, Any]) -> dict[str, Any]:
        path = (item.get("path") or "").strip()
        if not path:
            return _result("")
        async with sem:
            try:
                return await asyncio.to_thread(
                    lookup_or_probe,
                    path,
                    item.get("size"),
                    item.get("mtime"),
                )
            except PathError:
                return _result(path)

    results = await asyncio.gather(*[one(item) for item in files])
    cache_persist()
    return list(results)

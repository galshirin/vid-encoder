from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any, Optional

from app.history import data_dir

_lock = threading.Lock()

DEFAULT_SETTINGS: dict[str, Any] = {
    "lan": False,
    "port": 8080,
}


def settings_path() -> Path:
    return data_dir() / "settings.json"


def _normalize(raw: dict[str, Any]) -> dict[str, Any]:
    lan = bool(raw.get("lan", DEFAULT_SETTINGS["lan"]))
    try:
        port = int(raw.get("port", DEFAULT_SETTINGS["port"]))
    except (TypeError, ValueError):
        port = int(DEFAULT_SETTINGS["port"])
    if port <= 0 or port > 65535:
        port = int(DEFAULT_SETTINGS["port"])
    return {"lan": lan, "port": port}


def _read_unlocked() -> dict[str, Any]:
    path = settings_path()
    if not path.is_file():
        return dict(DEFAULT_SETTINGS)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return dict(DEFAULT_SETTINGS)
    if not isinstance(data, dict):
        return dict(DEFAULT_SETTINGS)
    return _normalize(data)


def _write_unlocked(settings: dict[str, Any]) -> dict[str, Any]:
    normalized = _normalize(settings)
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(normalized, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
    return normalized


def load_settings() -> dict[str, Any]:
    with _lock:
        return _read_unlocked()


def save_settings(
    *,
    lan: Optional[bool] = None,
    port: Optional[int] = None,
) -> dict[str, Any]:
    with _lock:
        current = _read_unlocked()
        if lan is not None:
            current["lan"] = bool(lan)
        if port is not None:
            current["port"] = int(port)
        return _write_unlocked(current)

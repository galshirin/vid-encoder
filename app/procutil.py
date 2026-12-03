"""Helpers for spawning child processes without flashing Windows consoles."""

from __future__ import annotations

import subprocess
import sys
from typing import Any


def hidden_run_kwargs() -> dict[str, Any]:
    """Extra kwargs for subprocess.run / Popen on this platform.

    Windowed (console-less) desktop builds on Windows otherwise flash a console
    for every ffmpeg/ffprobe invocation — most visible when browsing folders
    and probing many video durations.
    """
    if sys.platform != "win32":
        return {}
    # CREATE_NO_WINDOW is available on Python 3.7+ (Windows).
    return {"creationflags": subprocess.CREATE_NO_WINDOW}


def run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[Any]:
    """subprocess.run with Windows console-hide flags merged in."""
    merged = {**hidden_run_kwargs(), **kwargs}
    return subprocess.run(args, **merged)

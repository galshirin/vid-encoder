from __future__ import annotations

import subprocess
from pathlib import Path

from app.platform.base import PickerError


class MacOSPlatform:
    name = "macos"

    def allowed_roots(self) -> list[Path]:
        roots = [
            Path.home(),
            Path("/Users"),
            Path("/Volumes"),
            Path("/tmp"),
            Path("/private/tmp"),
        ]
        unique: list[Path] = []
        seen: set[str] = set()
        for root in roots:
            key = str(root)
            if key not in seen:
                unique.append(root)
                seen.add(key)
        return unique

    def shortcuts(self) -> list[dict[str, str]]:
        return [
            {"name": "Home", "path": str(Path.home())},
            {"name": "Volumes (SMB & disks)", "path": "/Volumes"},
            {"name": "Users", "path": "/Users"},
        ]

    def ffmpeg_extra_bin_dirs(self) -> tuple[str, ...]:
        return (
            "/opt/homebrew/bin",
            "/usr/local/bin",
            "/opt/homebrew/opt/ffmpeg/bin",
            "/usr/local/opt/ffmpeg/bin",
        )

    def ffmpeg_install_hint(self) -> str:
        from app.resources import is_frozen

        if is_frozen():
            return (
                "Bundled FFmpeg is missing from this app. "
                "Reinstall Vid Encoder or place ffmpeg/ffprobe in the app Resources/bin folder."
            )
        return (
            "FFmpeg is not installed or not on PATH. "
            "Install it with: brew install ffmpeg"
        )

    def after_attach_webview_close_guard(self, window, on_closing) -> None:
        # Cmd+Q is handled by pywebview's NSApplication terminate path, which
        # already consults window.events.closing (same handler as the red close button).
        return None

    def pick_open_file(self) -> str:
        script = 'POSIX path of (choose file with prompt "Select a video to encode")'
        return _osascript(script)

    def pick_save_file(self, default_name: str = "video_encoded.mp4") -> str:
        safe = (default_name or "video_encoded.mp4").replace("\\", "\\\\").replace('"', '\\"')
        script = (
            'POSIX path of (choose file name with prompt "Save encoded MP4" '
            f'default name "{safe}")'
        )
        return _osascript(script)

    def pick_folder(self) -> str:
        script = 'POSIX path of (choose folder with prompt "Select an output folder")'
        return _osascript(script)


def _osascript(script: str, timeout: int = 300) -> str:
    try:
        result = subprocess.run(
            ["osascript"],
            input=script,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except FileNotFoundError as exc:
        raise PickerError("osascript is not available on this Mac") from exc
    except subprocess.TimeoutExpired as exc:
        raise PickerError("The file dialog timed out") from exc
    if result.returncode != 0:
        err = (result.stderr or result.stdout or "").strip()
        if "User canceled" in err or "User cancelled" in err:
            raise PickerError("cancelled")
        raise PickerError(err or "File dialog failed")
    value = (result.stdout or "").strip()
    if not value:
        raise PickerError("File dialog returned no path")
    return value

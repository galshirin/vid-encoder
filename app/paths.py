from __future__ import annotations

import os
import subprocess
import uuid
from pathlib import Path
from typing import Iterable, Optional

AUDIO_EXTENSIONS = {
    ".mp3",
    ".m4a",
    ".aac",
    ".wav",
    ".flac",
    ".ogg",
    ".oga",
    ".wma",
    ".aiff",
    ".aif",
    ".opus",
    ".caf",
    ".ac3",
    ".eac3",
}

VIDEO_EXTENSIONS = {
    ".mp4",
    ".m4v",
    ".mov",
    ".mkv",
    ".avi",
    ".webm",
    ".mts",
    ".m2ts",
    ".wmv",
    ".flv",
    ".ts",
    ".mpg",
    ".mpeg",
    ".3gp",
    ".ogv",
    ".mxf",
}

MEDIA_EXTENSIONS = VIDEO_EXTENSIONS | AUDIO_EXTENSIONS


def is_media_suffix(suffix: str) -> bool:
    return (suffix or "").lower() in MEDIA_EXTENSIONS


class PathError(ValueError):
    pass


def home_dir() -> Path:
    return Path.home()


def allowed_roots() -> list[Path]:
    roots = [home_dir(), Path("/Users"), Path("/Volumes"), Path("/tmp"), Path("/private/tmp")]
    unique: list[Path] = []
    seen: set[str] = set()
    for root in roots:
        key = str(root)
        if key not in seen:
            unique.append(root)
            seen.add(key)
    return unique


def shortcuts() -> list[dict[str, str]]:
    items = [
        {"name": "Home", "path": str(home_dir())},
        {"name": "Volumes (SMB & disks)", "path": "/Volumes"},
        {"name": "Users", "path": "/Users"},
    ]
    return items


def normalize_absolute(path: str) -> Path:
    if not path or not path.strip():
        raise PathError("Path is required")
    if "\x00" in path:
        raise PathError("Invalid path")
    raw = Path(path.strip()).expanduser()
    if not raw.is_absolute():
        raise PathError("Path must be absolute (for example /Users/... or /Volumes/...)")
    return raw


def _is_relative_to(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def is_allowed_path(path: Path, roots: Optional[Iterable[Path]] = None) -> bool:
    check_roots = list(roots) if roots is not None else allowed_roots()
    candidates = [path]
    try:
        candidates.append(path.resolve())
    except OSError:
        pass
    for candidate in candidates:
        for root in check_roots:
            if candidate == root or _is_relative_to(candidate, root):
                return True
            try:
                resolved_root = root.resolve()
            except OSError:
                continue
            if candidate == resolved_root or _is_relative_to(candidate, resolved_root):
                return True
    return False


def ensure_allowed(path: Path) -> Path:
    if not is_allowed_path(path):
        allowed = ", ".join(str(r) for r in allowed_roots())
        raise PathError(f"Path is outside allowed locations ({allowed})")
    return path


def entry_stat_fields(entry: os.DirEntry, *, is_file: bool) -> dict:
    """Size, mtime, and birth time (macOS st_birthtime) for a directory entry."""
    size = None
    mtime = None
    birthtime = None
    try:
        st = entry.stat(follow_symlinks=False)
    except OSError:
        return {"size": None, "mtime": None, "birthtime": None}
    if is_file:
        try:
            size = int(st.st_size)
        except (TypeError, ValueError, OverflowError):
            size = None
    try:
        mtime = float(st.st_mtime)
    except (TypeError, ValueError):
        mtime = None
    raw_birth = getattr(st, "st_birthtime", None)
    if raw_birth not in (None, 0):
        try:
            birthtime = float(raw_birth)
        except (TypeError, ValueError):
            birthtime = None
    return {"size": size, "mtime": mtime, "birthtime": birthtime}


def parent_or_none(path: Path) -> Optional[str]:
    parent = path.parent
    if parent == path or str(parent) == "/":
        return None
    if is_allowed_path(parent):
        return str(parent)
    return None


def list_dir(path: str, videos_only: bool = False) -> dict:
    if not path:
        return {
            "path": "",
            "parent": None,
            "writable": False,
            "entries": [
                {
                    "name": item["name"],
                    "path": item["path"],
                    "type": "dir",
                    "size": None,
                    "mtime": None,
                    "birthtime": None,
                    "is_video": False,
                    "is_media": False,
                    "duration": None,
                }
                for item in shortcuts()
            ],
            "shortcuts": shortcuts(),
        }

    directory = ensure_allowed(normalize_absolute(path))
    if not directory.exists():
        raise PathError(f"Folder not found: {directory}")
    if not directory.is_dir():
        raise PathError(f"Not a folder: {directory}")

    entries: list[dict] = []
    truncated = False
    max_entries = 800
    try:
        with os.scandir(directory) as iterator:
            for entry in iterator:
                if entry.name.startswith("."):
                    continue
                try:
                    is_dir = entry.is_dir(follow_symlinks=False)
                    is_file = entry.is_file(follow_symlinks=False)
                    is_link = entry.is_symlink()
                except OSError:
                    continue
                if not is_dir and not is_file:
                    continue
                suffix = Path(entry.name).suffix.lower()
                is_video = is_file and suffix in VIDEO_EXTENSIONS
                is_media = is_file and is_media_suffix(suffix)
                if videos_only and is_file and not is_video:
                    continue
                meta = entry_stat_fields(entry, is_file=is_file)
                entries.append(
                    {
                        "name": entry.name + ("/" if is_dir else ""),
                        "path": str(directory / entry.name),
                        "type": "dir" if is_dir else "file",
                        "size": meta["size"],
                        "mtime": meta["mtime"],
                        "birthtime": meta["birthtime"],
                        "is_video": is_video,
                        "is_media": is_media,
                        "duration": None,
                        "symlink": is_link,
                    }
                )
                if len(entries) >= max_entries:
                    truncated = True
                    break
    except PermissionError as exc:
        raise PathError(f"Permission denied listing {directory}") from exc
    except OSError as exc:
        raise PathError(f"Could not list {directory}: {exc}") from exc

    entries.sort(key=lambda item: (item["type"] != "dir", item["name"].lower()))
    return {
        "path": str(directory),
        "parent": parent_or_none(directory),
        "writable": os.access(directory, os.W_OK),
        "entries": entries,
        "truncated": truncated,
        "shortcuts": shortcuts(),
    }


def path_is_writable_dir(directory: Path) -> tuple[bool, str]:
    if not directory.exists():
        return False, f"Folder does not exist: {directory}"
    if not directory.is_dir():
        return False, f"Not a folder: {directory}"
    probe_name = directory / f".vid-encoder-write-test-{uuid.uuid4().hex[:8]}"
    try:
        with open(probe_name, "wb") as handle:
            handle.write(b"")
        probe_name.unlink(missing_ok=True)
        return True, "ok"
    except OSError as exc:
        try:
            probe_name.unlink(missing_ok=True)
        except OSError:
            pass
        return False, f"Folder is not writable: {directory} ({exc})"


def validate_input_file(path: str) -> Path:
    file_path = ensure_allowed(normalize_absolute(path))
    if not file_path.exists():
        raise PathError(f"Input file not found: {file_path}")
    if not file_path.is_file():
        raise PathError(f"Input is not a file: {file_path}")
    if not os.access(file_path, os.R_OK):
        raise PathError(f"Input file is not readable: {file_path}")
    return file_path


def validate_output_file(path: str, input_path: Optional[str] = None) -> Path:
    from app.ffmpeg import resolve_output_path

    raw = normalize_absolute(path)
    if input_path:
        out = resolve_output_path(input_path, str(raw))
    else:
        out = raw
        if out.exists() and out.is_dir():
            raise PathError("Output path is a folder; include a file name ending in .mp4")
        if out.suffix.lower() != ".mp4":
            out = out.with_suffix(".mp4")
    ensure_allowed(out.parent)
    ok, message = path_is_writable_dir(out.parent)
    if not ok:
        raise PathError(message)
    if out.exists() and out.is_dir():
        raise PathError("Output path is a folder; pick a file name ending in .mp4")
    return out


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
        raise PathError("osascript is not available on this Mac") from exc
    except subprocess.TimeoutExpired as exc:
        raise PathError("The file dialog timed out") from exc
    if result.returncode != 0:
        err = (result.stderr or result.stdout or "").strip()
        if "User canceled" in err or "User cancelled" in err:
            raise PathError("cancelled")
        raise PathError(err or "File dialog failed")
    value = (result.stdout or "").strip()
    if not value:
        raise PathError("File dialog returned no path")
    return value


def pick_open_file() -> str:
    script = 'POSIX path of (choose file with prompt "Select a video to encode")'
    return _osascript(script)


def pick_save_file(default_name: str = "video_encoded.mp4") -> str:
    safe = (default_name or "video_encoded.mp4").replace("\\", "\\\\").replace('"', '\\"')
    script = (
        'POSIX path of (choose file name with prompt "Save encoded MP4" '
        f'default name "{safe}")'
    )
    return _osascript(script)


def pick_folder() -> str:
    script = 'POSIX path of (choose folder with prompt "Select an output folder")'
    return _osascript(script)



from __future__ import annotations

import sys
from pathlib import Path
from typing import Optional


def is_frozen() -> bool:
    return bool(getattr(sys, "frozen", False)) or hasattr(sys, "_MEIPASS")


def meipass_dir() -> Optional[Path]:
    raw = getattr(sys, "_MEIPASS", None)
    if not raw:
        return None
    return Path(raw)


def mac_app_contents() -> Optional[Path]:
    """Return .../Foo.app/Contents when running from a macOS app bundle."""
    exe = Path(sys.executable).resolve()
    for parent in (exe.parent, *exe.parents):
        if parent.name == "MacOS" and parent.parent.name == "Contents":
            return parent.parent
    return None


def package_root() -> Path:
    """Directory that contains the `app` package in source or frozen layouts."""
    frozen = meipass_dir()
    if frozen is not None:
        candidate = frozen / "app"
        if candidate.is_dir():
            return candidate
        return frozen
    return Path(__file__).resolve().parent


def static_dir() -> Path:
    root = package_root()
    for candidate in (root / "static", root / "app" / "static"):
        if candidate.is_dir():
            return candidate
    return Path(__file__).resolve().parent / "static"


def bundled_ffmpeg_dirs() -> tuple[str, ...]:
    dirs: list[str] = []
    contents = mac_app_contents()
    if contents is not None:
        dirs.append(str(contents / "Resources" / "bin"))
        dirs.append(str(contents / "MacOS"))
    frozen = meipass_dir()
    if frozen is not None:
        dirs.append(str(frozen / "bin"))
        dirs.append(str(frozen / "Resources" / "bin"))
    # Dev convenience: local vendor trees next to the repo packaging folder.
    vendor_root = Path(__file__).resolve().parents[1] / "packaging" / "macos" / "vendor" / "ffmpeg"
    import platform as py_platform

    machine = py_platform.machine()
    for candidate in (
        vendor_root / machine,
        vendor_root,  # legacy flat layout
    ):
        if candidate.is_dir():
            dirs.append(str(candidate))
    # Preserve order, drop duplicates.
    unique: list[str] = []
    seen: set[str] = set()
    for item in dirs:
        if item not in seen:
            unique.append(item)
            seen.add(item)
    return tuple(unique)

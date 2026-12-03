from __future__ import annotations

import platform as py_platform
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


def vendor_ffmpeg_arch_names(machine: Optional[str] = None) -> tuple[str, ...]:
    """Candidate vendor subdirectory names for the host CPU.

    macOS fetch uses ``arm64`` / ``x86_64``; Windows fetch uses ``AMD64`` / ``ARM64``.
    Callers try each name so local vendor trees resolve across platforms.
    """
    raw = (machine if machine is not None else py_platform.machine() or "").strip()
    lower = raw.lower().replace("-", "_")
    names: list[str] = []
    if lower in ("amd64", "x86_64", "x64"):
        names.extend(["AMD64", "x86_64", "x64", "amd64"])
    elif lower in ("arm64", "aarch64"):
        names.extend(["ARM64", "arm64", "aarch64"])
    if raw and raw not in names:
        names.insert(0, raw)
    unique: list[str] = []
    seen: set[str] = set()
    for name in names:
        if name and name not in seen:
            unique.append(name)
            seen.add(name)
    return tuple(unique)


def packaging_dir() -> Path:
    """Repo ``packaging/`` directory (source tree); unused when fully frozen."""
    return Path(__file__).resolve().parents[1] / "packaging"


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
    packaging_root = packaging_dir()
    arch_names = vendor_ffmpeg_arch_names()
    for os_name in ("macos", "windows"):
        vendor_root = packaging_root / os_name / "vendor" / "ffmpeg"
        for arch in arch_names:
            candidate = vendor_root / arch
            if candidate.is_dir():
                dirs.append(str(candidate))
        if vendor_root.is_dir():
            dirs.append(str(vendor_root))  # legacy flat layout
    # Preserve order, drop duplicates.
    unique: list[str] = []
    seen: set[str] = set()
    for item in dirs:
        if item not in seen:
            unique.append(item)
            seen.add(item)
    return tuple(unique)

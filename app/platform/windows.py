from __future__ import annotations

import string
import sys
from pathlib import Path
from typing import Optional

from app.platform.base import PickerError


class WindowsPlatform:
    name = "windows"

    def allowed_roots(self) -> list[Path]:
        roots = [Path.home()]
        for drive in _fixed_drives():
            roots.append(drive)
        unique: list[Path] = []
        seen: set[str] = set()
        for root in roots:
            key = str(root).upper()
            if key not in seen:
                unique.append(root)
                seen.add(key)
        return unique

    def shortcuts(self) -> list[dict[str, str]]:
        items = [{"name": "Home", "path": str(Path.home())}]
        for drive in _fixed_drives():
            letter = str(drive).rstrip("\\/")
            items.append({"name": f"Drive {letter}", "path": str(drive)})
        return items

    def ffmpeg_extra_bin_dirs(self) -> tuple[str, ...]:
        # Prefer PATH; optional common install locations as fallback.
        local = Path.home() / "AppData" / "Local"
        program_files = Path(r"C:\Program Files")
        program_files_x86 = Path(r"C:\Program Files (x86)")
        candidates = [
            str(local / "Microsoft" / "WinGet" / "Links"),
            str(local / "Programs" / "ffmpeg" / "bin"),
            str(program_files / "ffmpeg" / "bin"),
            str(program_files_x86 / "ffmpeg" / "bin"),
        ]
        return tuple(candidates)

    def ffmpeg_install_hint(self) -> str:
        return (
            "FFmpeg is not installed or not on PATH. "
            "Install it with winget (winget install Gyan.FFmpeg) or add ffmpeg.exe to PATH."
        )

    def after_attach_webview_close_guard(self, window, on_closing) -> None:
        # Window X / Alt+F4 go through pywebview FormClosing → events.closing.
        # Reserved for future Win32-specific quit hooks if needed.
        return None

    def pick_open_file(self) -> str:
        return _tk_dialog("open")

    def pick_save_file(self, default_name: str = "video_encoded.mp4") -> str:
        return _tk_dialog("save", default_name=default_name or "video_encoded.mp4")

    def pick_folder(self) -> str:
        return _tk_dialog("folder")


def _fixed_drives() -> list[Path]:
    drives: list[Path] = []
    if sys.platform != "win32":
        return drives
    try:
        import ctypes

        bitmask = ctypes.windll.kernel32.GetLogicalDrives()
        get_type = ctypes.windll.kernel32.GetDriveTypeW
    except (AttributeError, OSError):
        for letter in string.ascii_uppercase:
            root = Path(f"{letter}:\\")
            if root.exists():
                drives.append(root)
        return drives

    drive_fixed = 3  # DRIVE_FIXED
    for index, letter in enumerate(string.ascii_uppercase):
        if not bitmask & (1 << index):
            continue
        root = f"{letter}:\\"
        try:
            if get_type(root) == drive_fixed:
                drives.append(Path(root))
        except OSError:
            continue
    return drives


def _tk_dialog(kind: str, default_name: str = "video_encoded.mp4") -> str:
    try:
        import tkinter as tk
        from tkinter import filedialog
    except ImportError as exc:
        raise PickerError(
            "Native file dialogs need tkinter. Use Browse or paste a path instead."
        ) from exc

    root: Optional[tk.Tk] = None
    try:
        root = tk.Tk()
        root.withdraw()
        try:
            root.attributes("-topmost", True)
        except tk.TclError:
            pass
        filetypes = [
            ("Video files", "*.mp4 *.mov *.mkv *.avi *.webm *.m4v *.mts *.m2ts *.wmv *.ts *.mpg *.mpeg"),
            ("All files", "*.*"),
        ]
        if kind == "open":
            path = filedialog.askopenfilename(
                title="Select a video to encode",
                filetypes=filetypes,
            )
        elif kind == "save":
            path = filedialog.asksaveasfilename(
                title="Save encoded MP4",
                defaultextension=".mp4",
                initialfile=default_name,
                filetypes=[("MP4 video", "*.mp4"), ("All files", "*.*")],
            )
        elif kind == "folder":
            path = filedialog.askdirectory(title="Select an output folder")
        else:
            raise PickerError(f"Unknown dialog kind: {kind}")
    except PickerError:
        raise
    except Exception as exc:  # noqa: BLE001
        raise PickerError(f"File dialog failed: {exc}") from exc
    finally:
        if root is not None:
            try:
                root.destroy()
            except Exception:  # noqa: BLE001
                pass

    if not path:
        raise PickerError("cancelled")
    return str(path)

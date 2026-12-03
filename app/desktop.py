from __future__ import annotations

import os
import sys
from pathlib import Path


def _ensure_stdio() -> None:
    """Windowed PyInstaller builds set stdout/stderr to None; uvicorn logging needs isatty()."""
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w", encoding="utf-8")  # noqa: SIM115


def _clear_zone_identifier(path: Path) -> None:
    """Remove Windows Mark-of-the-Web ADS so .NET can load downloaded DLLs."""
    try:
        os.remove(f"{path}:Zone.Identifier")
    except OSError:
        pass


def _prepare_windows_frozen_webview() -> None:
    """Fix pythonnet/pywebview under a PyInstaller onedir build.

    GitHub (and other browser) downloads attach Zone.Identifier to extracted
    files. That blocks .NET from loading Python.Runtime.dll and crashes with:
      Failed to resolve Python.Runtime.Loader.Initialize
    Clearing the ADS before importing webview avoids a manual Unblock step.
    Also point PYTHONNET_PYDLL at the bundled python DLL when frozen.
    """
    if sys.platform != "win32":
        return
    meipass = getattr(sys, "_MEIPASS", None)
    if not meipass:
        return

    base = Path(meipass)
    for path in base.rglob("*.dll"):
        # pythonnet + WebView2 interop are the sensitive ones; clearing all
        # bundled DLLs is cheap and avoids missing a shim.
        _clear_zone_identifier(path)

    if not os.environ.get("PYTHONNET_PYDLL"):
        for name in (
            f"python{sys.version_info.major}{sys.version_info.minor}.dll",
            f"python{sys.version_info.major}.dll",
            "python3.dll",
        ):
            candidate = base / name
            if candidate.is_file():
                os.environ["PYTHONNET_PYDLL"] = str(candidate.resolve())
                break


def main() -> None:
    _ensure_stdio()
    _prepare_windows_frozen_webview()

    from app.main import app
    from app.platform.desktop_shell import attach_active_job_close_guard
    from app.runtime_server import set_window, start_server, stop_server, ui_url

    start_server(app)

    import webview

    window = webview.create_window(
        "Vid Encoder",
        ui_url(),
        width=1200,
        height=900,
        min_size=(900, 640),
    )
    set_window(window)
    attach_active_job_close_guard(window)
    webview.start()
    stop_server()


if __name__ == "__main__":
    main()

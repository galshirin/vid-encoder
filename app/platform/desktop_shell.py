from __future__ import annotations

from typing import Any, Callable

from app.jobs import has_running_job
from app.platform.detect import get_platform

QUIT_WHILE_BUSY_TITLE = "Encode in progress"
QUIT_WHILE_BUSY_MESSAGE = (
    "A job is still running. Quit anyway? The encode will be stopped."
)


def attach_active_job_close_guard(window: Any) -> None:
    """Block window close / app quit while an encode is running unless confirmed.

    Shared across desktop shells. pywebview routes macOS Cmd+Q and Windows
    close (X / Alt+F4) through ``window.events.closing``; OS adapters may add
    extra hooks via ``after_attach_webview_close_guard``.
    """

    def on_closing() -> bool:
        if not has_running_job():
            return True
        confirm = getattr(window, "create_confirmation_dialog", None)
        if not callable(confirm):
            # Fail closed: keep the window open if we cannot ask.
            return False
        # True → allow quit; False → cancel (pywebview treats False as cancel).
        return bool(confirm(QUIT_WHILE_BUSY_TITLE, QUIT_WHILE_BUSY_MESSAGE))

    window.events.closing += on_closing
    get_platform().after_attach_webview_close_guard(window, on_closing)


def close_allowed_for_busy_state(
    *,
    busy: bool,
    confirm: Callable[[], bool],
) -> bool:
    """Pure helper for tests: True means allow close/quit."""
    if not busy:
        return True
    return bool(confirm())

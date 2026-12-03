from __future__ import annotations

from app.main import app
from app.platform.desktop_shell import attach_active_job_close_guard
from app.runtime_server import set_window, start_server, stop_server, ui_url


def main() -> None:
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

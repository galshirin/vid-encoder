from __future__ import annotations

import socket
import threading
import time
from typing import Any, Optional

import uvicorn

from app.net import freeze_listen_config, listen_host, listen_port, resolve_host, resolve_port

_lock = threading.Lock()
_server: Optional[uvicorn.Server] = None
_thread: Optional[threading.Thread] = None
_window: Any = None
_rebinding = False
_rebind_supported = False


def rebind_supported() -> bool:
    return _rebind_supported


def is_rebinding() -> bool:
    return _rebinding


def set_window(window: Any) -> None:
    global _window
    _window = window


def _wait_for_port(host: str, port: int, timeout: float = 20.0) -> None:
    probe_host = "127.0.0.1" if host in {"0.0.0.0", "::", "[::]"} else host
    deadline = time.time() + timeout
    last_error: Optional[OSError] = None
    while time.time() < deadline:
        try:
            with socket.create_connection((probe_host, port), timeout=0.4):
                return
        except OSError as exc:
            last_error = exc
            time.sleep(0.05)
    raise RuntimeError(f"Server did not start on {probe_host}:{port}") from last_error


def ui_url(port: Optional[int] = None) -> str:
    use_port = listen_port() if port is None else int(port)
    return f"http://127.0.0.1:{use_port}"


def _spawn(host: str, port: int, app: Any) -> None:
    global _server, _thread
    from app import net as net_mod

    net_mod._runtime_host = host
    net_mod._runtime_port = port
    config = uvicorn.Config(app, host=host, port=port, log_level="info", reload=False)
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, name="vid-encoder-uvicorn", daemon=True)
    _server = server
    _thread = thread
    thread.start()


def start_server(app: Any) -> tuple[str, int]:
    """Start uvicorn in a daemon thread and enable in-process rebind."""
    global _rebind_supported
    with _lock:
        if _thread is not None and _thread.is_alive():
            raise RuntimeError("Server is already running")
        host, port = freeze_listen_config()
        _spawn(host, port, app)
        _rebind_supported = True
    _wait_for_port(listen_host(), listen_port())
    return listen_host(), listen_port()


def stop_server(timeout: float = 10.0) -> None:
    global _server, _thread
    with _lock:
        server = _server
        thread = _thread
        _server = None
        _thread = None
    if server is not None:
        server.should_exit = True
    if thread is not None:
        thread.join(timeout=timeout)


def rebind_to_settings() -> dict[str, Any]:
    """Stop and restart uvicorn using the current settings/env bind."""
    global _rebinding
    from app.main import app

    old_port = listen_port()
    desired_host = resolve_host()
    desired_port = resolve_port()
    with _lock:
        if not _rebind_supported:
            raise RuntimeError("In-process rebind is not available in this mode")
        if _rebinding:
            raise RuntimeError("A network rebind is already in progress")
        _rebinding = True
    try:
        stop_server()
        with _lock:
            _spawn(desired_host, desired_port, app)
        _wait_for_port(desired_host, desired_port)
        url = ui_url(desired_port)
        window = _window
        if window is not None:
            try:
                window.load_url(url)
            except Exception:
                pass
        return {
            "host": desired_host,
            "port": desired_port,
            "url": url,
            "port_changed": desired_port != old_port,
        }
    finally:
        with _lock:
            _rebinding = False


def schedule_rebind(delay: float = 0.35) -> None:
    """Apply bind changes after the current HTTP response can flush."""

    def _run() -> None:
        time.sleep(delay)
        try:
            rebind_to_settings()
        except Exception as exc:  # noqa: BLE001
            print(f"Network rebind failed: {exc}", flush=True)

    threading.Thread(target=_run, name="vid-encoder-rebind", daemon=True).start()

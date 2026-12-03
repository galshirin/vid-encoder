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


def _probe_host(host: str) -> str:
    return "127.0.0.1" if host in {"0.0.0.0", "::", "[::]"} else host


def _port_is_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((_probe_host(host), port), timeout=0.4):
            return True
    except OSError:
        return False


def _wait_for_port(host: str, port: int, timeout: float = 20.0) -> None:
    deadline = time.time() + timeout
    last_error: Optional[OSError] = None
    while time.time() < deadline:
        try:
            with socket.create_connection((_probe_host(host), port), timeout=0.4):
                return
        except OSError as exc:
            last_error = exc
            time.sleep(0.05)
    raise RuntimeError(f"Server did not start on {_probe_host(host)}:{port}") from last_error


def _wait_for_port_closed(host: str, port: int, timeout: float = 10.0) -> None:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if not _port_is_open(host, port):
            return
        time.sleep(0.05)
    raise RuntimeError(f"Port {_probe_host(host)}:{port} did not release after stop")


def ui_url(port: Optional[int] = None) -> str:
    use_port = listen_port() if port is None else int(port)
    return f"http://127.0.0.1:{use_port}"


def _spawn(host: str, port: int, app: Any) -> None:
    global _server, _thread
    from app import net as net_mod

    net_mod._runtime_host = host
    net_mod._runtime_port = port
    # use_colors=False avoids uvicorn formatters calling sys.stdout.isatty() when
    # stdout is None (PyInstaller windowed / console=False builds on Windows).
    # timeout_graceful_shutdown keeps threaded stop from hanging on open SSE /
    # keep-alive sockets (WebView EventSource) when force_exit is also set.
    config = uvicorn.Config(
        app,
        host=host,
        port=port,
        log_level="info",
        reload=False,
        use_colors=False,
        timeout_graceful_shutdown=2,
    )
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
        host = listen_host()
        port = listen_port()
        _server = None
        _thread = None
    if server is not None:
        # force_exit is required: the desktop UI holds an EventSource (/api/events).
        # Without it, uvicorn waits forever for connections (graceful timeout default
        # is None) and rebind appears stuck on "Applying network settings…".
        server.should_exit = True
        server.force_exit = True
    if thread is not None:
        thread.join(timeout=timeout)
        if thread.is_alive():
            raise RuntimeError("Server thread did not exit during stop")
    # Avoid racing a respawn while the previous bind still holds the socket.
    try:
        _wait_for_port_closed(host, port, timeout=min(5.0, timeout))
    except RuntimeError:
        # Port may have been unbound already, or owned by something else.
        if _port_is_open(host, port):
            raise


def rebind_to_settings() -> dict[str, Any]:
    """Stop and restart uvicorn using the current settings/env bind."""
    global _rebinding
    from app.main import app

    old_host = listen_host()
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
        try:
            _wait_for_port(desired_host, desired_port)
        except Exception:
            # Last-ditch: try to bring the previous bind back so the UI is not dead.
            if (desired_host, desired_port) != (old_host, old_port):
                try:
                    stop_server(timeout=5.0)
                except Exception:
                    pass
                with _lock:
                    _spawn(old_host, old_port, app)
                _wait_for_port(old_host, old_port)
            raise
        url = ui_url(desired_port)
        # Clear the flag before load_url — pywebview may block until navigation finishes.
        with _lock:
            _rebinding = False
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
            # Best-effort: bring a server back so the desktop UI is not dead.
            try:
                from app.main import app

                with _lock:
                    alive = _thread is not None and _thread.is_alive()
                if not alive:
                    host = resolve_host()
                    port = resolve_port()
                    with _lock:
                        _spawn(host, port, app)
                    _wait_for_port(host, port, timeout=10.0)
                    window = _window
                    if window is not None:
                        try:
                            window.load_url(ui_url(port))
                        except Exception:
                            pass
            except Exception as recover_exc:  # noqa: BLE001
                print(f"Network rebind recovery failed: {recover_exc}", flush=True)

    threading.Thread(target=_run, name="vid-encoder-rebind", daemon=True).start()

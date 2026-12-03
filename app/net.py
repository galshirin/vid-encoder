from __future__ import annotations

import os
import socket
from typing import Optional

from app.settings import load_settings

_runtime_host: Optional[str] = None
_runtime_port: Optional[int] = None


def _parse_port(raw: str, fallback: int = 8080) -> int:
    try:
        port = int(str(raw).strip())
    except (TypeError, ValueError):
        return fallback
    if port <= 0 or port > 65535:
        return fallback
    return port


def configured_lan() -> bool:
    return bool(load_settings().get("lan", False))


def configured_port() -> int:
    env = os.environ.get("VID_ENCODER_PORT")
    if env is not None and str(env).strip() != "":
        return _parse_port(env)
    return _parse_port(str(load_settings().get("port", 8080)))


def resolve_host() -> str:
    env = os.environ.get("VID_ENCODER_HOST")
    if env is not None and str(env).strip() != "":
        return str(env).strip()
    return "0.0.0.0" if configured_lan() else "127.0.0.1"


def resolve_port() -> int:
    return configured_port()


def predicted_listen(lan: bool, port: int) -> tuple[str, int]:
    """What resolve_host/port would return if settings were lan/port (env still wins)."""
    env_host = os.environ.get("VID_ENCODER_HOST")
    if env_host is not None and str(env_host).strip() != "":
        host = str(env_host).strip()
    else:
        host = "0.0.0.0" if lan else "127.0.0.1"
    env_port = os.environ.get("VID_ENCODER_PORT")
    if env_port is not None and str(env_port).strip() != "":
        use_port = _parse_port(env_port)
    else:
        use_port = _parse_port(str(port))
    return host, use_port


def freeze_listen_config() -> tuple[str, int]:
    """Lock the process bind address from current settings/env."""
    global _runtime_host, _runtime_port
    _runtime_host = resolve_host()
    _runtime_port = resolve_port()
    return _runtime_host, _runtime_port


def listen_host() -> str:
    if _runtime_host is not None:
        return _runtime_host
    return resolve_host()


def listen_port() -> int:
    if _runtime_port is not None:
        return _runtime_port
    return resolve_port()


def access_token() -> str:
    return os.environ.get("VID_ENCODER_TOKEN", "").strip()


def lan_ipv4() -> Optional[str]:
    try:
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.settimeout(0.3)
        sock.connect(("8.8.8.8", 80))
        ip = sock.getsockname()[0]
        sock.close()
        if ip and not ip.startswith("127."):
            return ip
    except OSError:
        pass
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith("127."):
                return ip
    except OSError:
        pass
    return None


def binds_lan(host: Optional[str] = None) -> bool:
    use_host = host if host is not None else listen_host()
    return use_host in {"0.0.0.0", "::", "[::]"}


def restart_required() -> bool:
    return resolve_host() != listen_host() or resolve_port() != listen_port()


def public_urls(port: Optional[int] = None) -> dict[str, Optional[str]]:
    use_port = port if port is not None else listen_port()
    urls: dict[str, Optional[str]] = {
        "localhost": f"http://127.0.0.1:{use_port}",
        "lan": None,
    }
    # Show a LAN address when currently bound for LAN, or when LAN is enabled in settings.
    if binds_lan() or configured_lan():
        lan = lan_ipv4()
        if lan:
            urls["lan"] = f"http://{lan}:{use_port}"
    return urls

from __future__ import annotations

import os
import socket
from typing import Optional


def listen_host() -> str:
    return os.environ.get("VID_ENCODER_HOST", "0.0.0.0").strip() or "0.0.0.0"


def listen_port() -> int:
    raw = os.environ.get("VID_ENCODER_PORT", "8080").strip() or "8080"
    try:
        port = int(raw)
    except ValueError:
        return 8080
    if port <= 0 or port > 65535:
        return 8080
    return port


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


def public_urls(port: Optional[int] = None) -> dict[str, Optional[str]]:
    use_port = port if port is not None else listen_port()
    lan = lan_ipv4()
    return {
        "localhost": f"http://127.0.0.1:{use_port}",
        "lan": f"http://{lan}:{use_port}" if lan else None,
    }

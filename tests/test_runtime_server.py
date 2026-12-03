from app import runtime_server


class _FakeServer:
    def __init__(self) -> None:
        self.should_exit = False
        self.force_exit = False


def test_stop_server_sets_force_exit(monkeypatch):
    fake = _FakeServer()
    joined = {"called": False}

    class _FakeThread:
        def is_alive(self) -> bool:
            return False

        def join(self, timeout=None) -> None:
            joined["called"] = True

    monkeypatch.setattr(runtime_server, "_server", fake)
    monkeypatch.setattr(runtime_server, "_thread", _FakeThread())
    monkeypatch.setattr(runtime_server, "listen_host", lambda: "127.0.0.1")
    monkeypatch.setattr(runtime_server, "listen_port", lambda: 8080)
    monkeypatch.setattr(runtime_server, "_wait_for_port_closed", lambda *a, **k: None)

    runtime_server.stop_server(timeout=1.0)

    assert fake.should_exit is True
    assert fake.force_exit is True
    assert joined["called"] is True
    assert runtime_server._server is None
    assert runtime_server._thread is None

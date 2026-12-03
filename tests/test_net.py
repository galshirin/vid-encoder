from app.net import binds_lan, listen_host, listen_port, public_urls, resolve_host


def test_default_bind_is_localhost(tmp_path, monkeypatch):
    monkeypatch.setenv("VID_ENCODER_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("VID_ENCODER_HOST", raising=False)
    monkeypatch.delenv("VID_ENCODER_PORT", raising=False)
    assert resolve_host() == "127.0.0.1"
    assert listen_host() == "127.0.0.1"
    assert listen_port() == 8080
    assert binds_lan() is False


def test_public_urls_localhost_only_when_lan_off(tmp_path, monkeypatch):
    monkeypatch.setenv("VID_ENCODER_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("VID_ENCODER_HOST", raising=False)
    urls = public_urls(8080)
    assert urls["localhost"] == "http://127.0.0.1:8080"
    assert urls["lan"] is None


def test_public_urls_lan_when_setting_enabled(tmp_path, monkeypatch):
    monkeypatch.setenv("VID_ENCODER_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("VID_ENCODER_HOST", raising=False)
    from app.settings import save_settings

    save_settings(lan=True, port=8080)
    monkeypatch.setattr("app.net.lan_ipv4", lambda: "192.168.1.50")
    urls = public_urls(8080)
    assert urls["lan"] == "http://192.168.1.50:8080"


def test_public_urls_includes_lan_when_bound_all_interfaces(tmp_path, monkeypatch):
    monkeypatch.setenv("VID_ENCODER_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("VID_ENCODER_HOST", "0.0.0.0")
    urls = public_urls(8080)
    assert urls["localhost"] == "http://127.0.0.1:8080"
    if urls["lan"]:
        assert urls["lan"].startswith("http://")
        assert urls["lan"].endswith(":8080")
        assert "127.0.0.1" not in urls["lan"]

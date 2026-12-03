from app.net import (
    binds_lan,
    configured_lan,
    configured_port,
    public_urls,
    resolve_host,
    resolve_port,
)
from app.settings import load_settings, save_settings, settings_path


def test_default_settings_lan_off(tmp_path, monkeypatch):
    monkeypatch.setenv("VID_ENCODER_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("VID_ENCODER_HOST", raising=False)
    monkeypatch.delenv("VID_ENCODER_PORT", raising=False)
    assert load_settings() == {"lan": False, "port": 8080}
    assert configured_lan() is False
    assert configured_port() == 8080
    assert resolve_host() == "127.0.0.1"
    assert resolve_port() == 8080
    assert binds_lan(resolve_host()) is False
    urls = public_urls(8080)
    assert urls["localhost"] == "http://127.0.0.1:8080"
    assert urls["lan"] is None


def test_save_settings_enables_lan_and_port(tmp_path, monkeypatch):
    monkeypatch.setenv("VID_ENCODER_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("VID_ENCODER_HOST", raising=False)
    monkeypatch.delenv("VID_ENCODER_PORT", raising=False)
    saved = save_settings(lan=True, port=9090)
    assert saved == {"lan": True, "port": 9090}
    assert settings_path() == tmp_path / "settings.json"
    assert settings_path().is_file()
    assert configured_lan() is True
    assert configured_port() == 9090
    assert resolve_host() == "0.0.0.0"


def test_env_overrides_settings_file(tmp_path, monkeypatch):
    monkeypatch.setenv("VID_ENCODER_DATA_DIR", str(tmp_path))
    save_settings(lan=True, port=9090)
    monkeypatch.setenv("VID_ENCODER_HOST", "127.0.0.1")
    monkeypatch.setenv("VID_ENCODER_PORT", "8111")
    assert resolve_host() == "127.0.0.1"
    assert resolve_port() == 8111

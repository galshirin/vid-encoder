from fastapi.testclient import TestClient

from app.history import append_record, record_from_job
from app.main import app


def test_index_and_status(tmp_path, monkeypatch):
    monkeypatch.setenv("VID_ENCODER_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("VID_ENCODER_HOST", raising=False)
    monkeypatch.delenv("VID_ENCODER_PORT", raising=False)
    with TestClient(app) as client:
        home = client.get("/")
        assert home.status_code == 200
        assert "Vid Encoder" in home.text
        assert 'name="codec"' in home.text
        assert 'value="speed" checked' in home.text
        assert "Encoder profile" not in home.text
        assert 'id="profile"' not in home.text
        assert "History" in home.text
        assert 'id="lan-enabled"' in home.text
        status = client.get("/api/status")
        assert status.status_code == 200
        data = status.json()
        assert "ffmpeg" in data
        assert "presets" in data
        assert "codecs" in data
        assert "platform" in data
        assert data["defaults"]["preset"] == "speed"
        assert isinstance(data["defaults"]["codec"], str)
        assert data["bind"]["host"] == "127.0.0.1"
        assert data["bind"]["port"] == 8080
        assert data["settings"] == {"lan": False, "port": 8080}
        assert data["lan_active"] is False
        assert data["urls"]["localhost"] == "http://127.0.0.1:8080"
        assert data["urls"]["lan"] is None
        assert data["auth_required"] is False
        jobs = client.get("/api/jobs")
        assert jobs.status_code == 200
        assert "jobs" in jobs.json()
        assert "history" in jobs.json()


def test_settings_api_persists(tmp_path, monkeypatch):
    monkeypatch.setenv("VID_ENCODER_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("VID_ENCODER_HOST", raising=False)
    monkeypatch.delenv("VID_ENCODER_PORT", raising=False)
    with TestClient(app) as client:
        res = client.put("/api/settings", json={"lan": True, "port": 9090})
        assert res.status_code == 200
        body = res.json()
        assert body["settings"] == {"lan": True, "port": 9090}
        assert body["rebind_supported"] is False
        assert body["rebinding"] is False
        assert body["restart_required"] is True
        got = client.get("/api/settings")
        assert got.status_code == 200
        assert got.json()["settings"] == {"lan": True, "port": 9090}


def test_settings_blocked_while_job_running(tmp_path, monkeypatch):
    monkeypatch.setenv("VID_ENCODER_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("VID_ENCODER_HOST", raising=False)
    monkeypatch.delenv("VID_ENCODER_PORT", raising=False)
    monkeypatch.setattr("app.main.has_running_job", lambda: True)
    with TestClient(app) as client:
        before = client.get("/api/settings").json()["settings"]
        res = client.put("/api/settings", json={"lan": True, "port": 9090})
        assert res.status_code == 409
        assert "running" in res.json()["detail"].lower()
        after = client.get("/api/settings").json()["settings"]
        assert after == before


def test_browse_durations_skips_non_media(tmp_path, monkeypatch):
    notes = tmp_path / "notes.txt"
    notes.write_text("hello")
    monkeypatch.setattr("app.paths.allowed_roots", lambda: [tmp_path])
    with TestClient(app) as client:
        res = client.post(
            "/api/browse/durations",
            json={"files": [{"path": str(notes), "size": 5, "mtime": 1}]},
        )
        assert res.status_code == 200
        item = res.json()["items"][0]
        assert item["duration"] is None
        assert item["duration_label"] == "—"
        assert item["width"] is None
        assert item["height"] is None
        assert item["resolution_label"] == "—"
        assert item["bit_rate"] is None
        assert item["bitrate_label"] == "—"


def test_browse_rejects_relative():
    with TestClient(app) as client:
        res = client.get("/api/browse", params={"path": "etc/passwd"})
        assert res.status_code == 400


def test_browse_shortcuts():
    with TestClient(app) as client:
        res = client.get("/api/browse")
        assert res.status_code == 200
        names = {item["name"] for item in res.json()["entries"]}
        assert "Home" in names
        # macOS lists Volumes; Windows lists fixed drives instead.
        assert any("Volumes" in name or name.startswith("Drive ") for name in names)


def test_history_api_list_delete_and_clear():
    append_record(
        record_from_job(
            {
                "id": "keep-me",
                "status": "done",
                "input_path": "/tmp/a.mov",
                "output_path": "/tmp/a_encoded.mp4",
                "codec": "hevc",
                "preset": "speed",
                "profile": "main",
                "resolution": {"mode": "original"},
                "started_at": "2026-11-23T00:00:00+00:00",
                "finished_at": "2026-11-23T00:01:00+00:00",
                "error": None,
            },
            input_size_bytes=1000,
            output_size_bytes=400,
            elapsed=60,
        )
    )
    append_record(
        record_from_job(
            {
                "id": "drop-me",
                "status": "failed",
                "input_path": "/tmp/b.mov",
                "output_path": "/tmp/b_encoded.mp4",
                "codec": "h264",
                "preset": "quality",
                "profile": "high",
                "resolution": {"mode": "factor", "scale_factor": 0.5},
                "started_at": "2026-11-23T00:00:00+00:00",
                "finished_at": "2026-11-23T00:00:05+00:00",
                "error": "ffmpeg died",
            },
            input_size_bytes=2000,
            elapsed=5,
        )
    )
    with TestClient(app) as client:
        listed = client.get("/api/history")
        assert listed.status_code == 200
        ids = [item["id"] for item in listed.json()["items"]]
        assert ids[0] == "drop-me"
        assert "keep-me" in ids
        drop = listed.json()["items"][0]
        assert drop["status"] == "failed"
        assert drop["output_size_bytes"] == 0
        assert drop["error"] == "ffmpeg died"
        removed = client.delete("/api/history/drop-me")
        assert removed.status_code == 200
        leftover = client.get("/api/history").json()["items"]
        assert [item["id"] for item in leftover] == ["keep-me"]
        cleared = client.delete("/api/history")
        assert cleared.status_code == 200
        assert client.get("/api/history").json()["items"] == []


def test_optional_token_blocks_without_secret(monkeypatch):
    monkeypatch.setenv("VID_ENCODER_TOKEN", "secret")
    with TestClient(app) as client:
        denied = client.get("/api/status")
        assert denied.status_code == 401
        allowed = client.get("/api/status", headers={"X-Vid-Encoder-Token": "secret"})
        assert allowed.status_code == 200
        query = client.get("/api/status", params={"token": "secret"})
        assert query.status_code == 200

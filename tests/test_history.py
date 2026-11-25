from app.history import (
    append_record,
    clear_history,
    collect_history_media,
    delete_record,
    elapsed_seconds,
    format_bytes,
    format_elapsed,
    list_history,
    public_history_item,
    record_from_job,
)
from app.models import JobCreate
from app.ffmpeg import DEFAULTS, HEVC_ENCODER, PRESETS, build_ffmpeg_command


def test_server_defaults_are_hevc_speed():
    assert DEFAULTS["codec"] == "hevc_videotoolbox"
    assert DEFAULTS["preset"] == "speed"
    cmd = build_ffmpeg_command(
        input_path="/tmp/in.mov",
        output_path="/tmp/out.mp4",
        codec="hevc_videotoolbox",
        ffmpeg_bin="ffmpeg",
        available_encoders={"hevc_videotoolbox"},
        platform_name="macos",
    )
    assert cmd[cmd.index("-c:v") + 1] == HEVC_ENCODER
    assert cmd[cmd.index("-q:v") + 1] == str(PRESETS["speed"]["q"])
    assert cmd[cmd.index("-realtime") + 1] == "1"


def test_jobcreate_defaults_hevc_speed():
    body = JobCreate(input_path="/tmp/in.mov", output_path="/tmp/out.mp4")
    # Legacy default alias; runtime status picks a concrete CodecChoice.id.
    assert body.codec == "hevc"
    assert body.preset == "speed"


def test_format_elapsed_human():
    assert format_elapsed(192) == "3m 12s"
    assert format_elapsed(5) == "5s"
    assert format_elapsed(3723) == "1h 2m 3s"
    assert format_elapsed(None) == "—"


def test_format_bytes_zero_and_large():
    assert format_bytes(0) == "0 B"
    assert format_bytes(1536).endswith("KB")
    assert "GB" in format_bytes(13_198_191_366)


def test_elapsed_uses_start_to_finish_not_queue_wait():
    started = "2026-11-23T00:12:52.951814+00:00"
    finished = "2026-11-23T00:40:40.120811+00:00"
    created = "2026-11-22T21:15:06.717527+00:00"
    elapsed = elapsed_seconds(started, finished)
    queued = elapsed_seconds(created, started)
    assert elapsed is not None and 1600 < elapsed < 1800
    assert queued is not None and queued > elapsed


def _job(**overrides):
    job = {
        "id": "abc123",
        "status": "done",
        "input_path": "/Volumes/in/clip.mov",
        "output_path": "/Volumes/out/clip_encoded.mp4",
        "codec": "hevc",
        "preset": "speed",
        "profile": "main",
        "resolution": {"mode": "pixels", "max_width": None, "max_height": 2048, "scale_factor": None},
        "started_at": "2026-11-23T00:00:00+00:00",
        "finished_at": "2026-11-23T00:03:12+00:00",
        "probe": {"size_bytes": 5_000_000},
        "error": None,
    }
    job.update(overrides)
    return job


def test_success_record_sizes_and_duration():
    record = record_from_job(
        _job(),
        input_size_bytes=5_000_000,
        output_size_bytes=1_200_000,
        elapsed=192,
    )
    assert record["status"] == "success"
    assert record["input_name"] == "clip.mov"
    assert record["output_name"] == "clip_encoded.mp4"
    assert record["codec"] == "hevc"
    assert record["preset"] == "speed"
    assert record["resolution"]["max_height"] == 2048
    assert record["input_size_bytes"] == 5_000_000
    assert record["output_size_bytes"] == 1_200_000
    assert record["elapsed_seconds"] == 192
    assert record["elapsed_label"] == "3m 12s"
    assert record["input_size_label"]
    assert record["output_size_label"]
    assert record["error"] is None
    assert record["length_label"] == "—"
    assert record["output_resolution_label"] == "—"
    assert record["output_bitrate_label"] == "—"
    assert record["created_label"]


def test_success_record_includes_probed_output_media():
    record = record_from_job(
        _job(),
        input_size_bytes=5_000_000,
        output_size_bytes=1_200_000,
        elapsed=192,
        length_seconds=12.5,
        output_width=1920,
        output_height=1080,
        output_bit_rate=5_000_000,
        output_created_ts=1_700_000_000,
    )
    assert record["length_label"] == "0:12"
    assert record["output_resolution_label"] == "1920×1080"
    assert record["output_bitrate_label"] == "5 Mbps"
    assert record["output_created_ts"] == 1_700_000_000
    assert record["created_label"] != "—"


def test_failed_record_uses_input_length_not_output_res(monkeypatch):
    def fake_probe(path, timeout=8):
        raise AssertionError("should use job.probe duration, not ffprobe")

    monkeypatch.setattr("app.duration.probe_media", fake_probe)
    media = collect_history_media(
        _job(status="failed", error="boom", probe={"duration": 192, "width": 3840, "height": 2160})
    )
    record = record_from_job(
        _job(status="failed", error="boom"),
        input_size_bytes=1000,
        elapsed=4,
        **media,
    )
    assert record["length_label"] == "3:12"
    assert record["output_resolution_label"] == "—"
    assert record["output_bitrate_label"] == "—"
    assert record["output_width"] is None


def test_collect_history_media_probes_successful_output(tmp_path, monkeypatch):
    out = tmp_path / "clip_encoded.mp4"
    out.write_bytes(b"x")

    def fake_probe(path, timeout=8):
        assert path == str(out)
        return {"duration": 64.0, "width": 1280, "height": 720, "bit_rate": 2_500_000}

    monkeypatch.setattr("app.duration.probe_media", fake_probe)
    media = collect_history_media(_job(status="done", output_path=str(out)))
    record = record_from_job(_job(output_path=str(out)), **media)
    assert record["length_label"] == "1:04"
    assert record["output_resolution_label"] == "1280×720"
    assert record["output_bitrate_label"] == "2.5 Mbps"
    assert record["output_created_ts"] is not None


def test_old_history_entries_missing_media_keys_show_dash():
    item = public_history_item(
        {
            "id": "old",
            "status": "success",
            "finished_at": "2026-11-23T00:03:12+00:00",
            "input_size_label": "1 MB",
        }
    )
    assert item["length_label"] == "—"
    assert item["output_resolution_label"] == "—"
    assert item["output_bitrate_label"] == "—"
    assert item["created_label"] != "—"


def test_failed_and_cancelled_have_zero_output_size():
    failed = record_from_job(
        _job(status="failed", error="boom"),
        input_size_bytes=1000,
        output_size_bytes=999,
        elapsed=4,
    )
    assert failed["status"] == "failed"
    assert failed["output_size_bytes"] == 0
    assert failed["output_size_label"] == "0 B"
    assert failed["error"] == "boom"

    cancelled = record_from_job(
        _job(status="cancelled", error="Cancelled"),
        input_size_bytes=1000,
        elapsed=1.2,
    )
    assert cancelled["status"] == "cancelled"
    assert cancelled["output_size_bytes"] == 0
    assert cancelled["elapsed_label"] == "1s"


def test_history_persists_newest_first():
    first = record_from_job(_job(id="one", status="done"))
    second = record_from_job(_job(id="two", status="failed", error="nope"))
    append_record(first)
    append_record(second)
    items = list_history()
    assert [item["id"] for item in items] == ["two", "one"]
    from app.history import history_path

    assert history_path().exists()
    assert delete_record("one") is True
    assert [item["id"] for item in list_history()] == ["two"]
    clear_history()
    assert list_history() == []

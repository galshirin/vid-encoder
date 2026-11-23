from pathlib import Path

from app.duration import (
    BROWSE_COLUMNS,
    DURATION_OVERSCAN,
    PROBE_CONCURRENCY,
    cache_get,
    cache_key,
    cache_record_complete,
    cache_set,
    length_label,
    lookup_or_probe,
    parse_ffprobe_duration,
    parse_ffprobe_media,
    bitrate_label,
    resolution_label,
    visible_probe_window,
)
from app.paths import is_media_suffix, list_dir
import app.duration as duration_mod


def test_media_suffixes_include_video_and_audio():
    assert is_media_suffix(".mp4")
    assert is_media_suffix(".MOV")
    assert is_media_suffix(".mkv")
    assert is_media_suffix(".mp3")
    assert is_media_suffix(".m4a")
    assert is_media_suffix(".wav")
    assert not is_media_suffix(".txt")
    assert not is_media_suffix("")


def test_length_label_human_readable():
    assert length_label(None) == "—"
    assert length_label(12) == "0:12"
    assert length_label(192) == "3:12"
    assert length_label(5025) == "1:23:45"


def test_resolution_and_bitrate_labels():
    assert resolution_label(1920, 1080) == "1920×1080"
    assert resolution_label(None, 1080) == "—"
    assert resolution_label(0, 720) == "—"
    assert bitrate_label(None) == "—"
    assert bitrate_label(0) == "—"
    assert bitrate_label(5_000_000) == "5 Mbps"
    assert bitrate_label(12_500_000) == "12.5 Mbps"
    assert bitrate_label(128_000) == "128 kbps"
    assert bitrate_label(800) == "0.8 kbps"


def test_parse_ffprobe_duration():
    assert parse_ffprobe_duration("12.5\n") == 12.5
    assert parse_ffprobe_duration("N/A") is None
    assert parse_ffprobe_duration("") is None
    assert parse_ffprobe_duration("-1") is None


def test_parse_ffprobe_media_duration_resolution_and_bitrate_fallback():
    video = parse_ffprobe_media(
        """
        {
          "streams": [
            {"codec_type": "video", "width": 1920, "height": 1080, "bit_rate": "4000000"},
            {"codec_type": "audio", "bit_rate": "128000"}
          ],
          "format": {"duration": "12.5", "bit_rate": "5128000"}
        }
        """
    )
    assert video == {
        "duration": 12.5,
        "width": 1920,
        "height": 1080,
        "bit_rate": 5128000,
    }

    fallback = parse_ffprobe_media(
        """
        {
          "streams": [
            {"codec_type": "video", "width": 1280, "height": 720, "bit_rate": "2500000"}
          ],
          "format": {"duration": "10"}
        }
        """
    )
    assert fallback["duration"] == 10.0
    assert fallback["width"] == 1280
    assert fallback["height"] == 720
    assert fallback["bit_rate"] == 2_500_000

    audio = parse_ffprobe_media(
        """
        {
          "streams": [{"codec_type": "audio", "bit_rate": "192000"}],
          "format": {"duration": "180", "bit_rate": "192000"}
        }
        """
    )
    assert audio["duration"] == 180.0
    assert audio["width"] is None
    assert audio["height"] is None
    assert audio["bit_rate"] == 192000

    missing = parse_ffprobe_media(
        '{"streams": [], "format": {"duration": "N/A", "bit_rate": "N/A"}}'
    )
    assert missing == {"duration": None, "width": None, "height": None, "bit_rate": None}


def test_list_dir_marks_media_without_duration(tmp_path, monkeypatch):
    (tmp_path / "clip.mp4").write_bytes(b"x")
    (tmp_path / "song.mp3").write_bytes(b"x")
    (tmp_path / "notes.txt").write_text("nope")
    (tmp_path / "folder").mkdir()
    monkeypatch.setattr("app.paths.allowed_roots", lambda: [tmp_path])
    listing = list_dir(str(tmp_path), videos_only=False)
    by_name = {entry["name"].rstrip("/"): entry for entry in listing["entries"]}
    assert by_name["clip.mp4"]["is_media"] is True
    assert by_name["clip.mp4"]["duration"] is None
    assert by_name["song.mp3"]["is_media"] is True
    assert by_name["notes.txt"]["is_media"] is False
    assert by_name["folder"]["is_media"] is False


def test_duration_cache_avoids_ffprobe(tmp_path, monkeypatch):
    media = tmp_path / "clip.mov"
    media.write_bytes(b"x")
    monkeypatch.setattr("app.paths.allowed_roots", lambda: [tmp_path])
    st = media.stat()
    cache_set(
        str(media),
        st.st_size,
        st.st_mtime,
        192.0,
        width=1920,
        height=1080,
        bit_rate=5_000_000,
        persist=True,
    )
    hit = cache_get(str(media), st.st_size, st.st_mtime)
    assert hit["duration"] == 192.0
    assert hit["width"] == 1920
    assert hit["bit_rate"] == 5_000_000

    def fail_probe(*_args, **_kwargs):
        raise AssertionError("ffprobe should not run on cache hit")

    monkeypatch.setattr("app.duration.probe_media", fail_probe)
    result = lookup_or_probe(str(media), st.st_size, st.st_mtime)
    assert result["duration"] == 192.0
    assert result["duration_label"] == "3:12"
    assert result["resolution_label"] == "1920×1080"
    assert result["bitrate_label"] == "5 Mbps"


def test_old_cache_missing_media_fields_reprobes(tmp_path, monkeypatch):
    media = tmp_path / "clip.mov"
    media.write_bytes(b"x")
    monkeypatch.setattr("app.paths.allowed_roots", lambda: [tmp_path])
    st = media.stat()
    key = cache_key(str(media), st.st_size, st.st_mtime)
    with duration_mod._lock:
        duration_mod._load_unlocked()
        duration_mod._cache[key] = {"duration": 12.0, "used": 1}
    assert not cache_record_complete(duration_mod._cache[key])

    def fake_probe(_path, timeout=2.5):
        return {"duration": 12.0, "width": 1280, "height": 720, "bit_rate": 2_500_000}

    monkeypatch.setattr("app.duration.probe_media", fake_probe)
    result = lookup_or_probe(str(media), st.st_size, st.st_mtime)
    assert result["width"] == 1280
    assert result["height"] == 720
    assert result["bit_rate"] == 2_500_000
    assert result["resolution_label"] == "1280×720"
    assert cache_record_complete(cache_get(str(media), st.st_size, st.st_mtime))


def test_cache_key_changes_with_mtime():
    assert cache_key("/a.mp4", 10, 1.0) != cache_key("/a.mp4", 10, 2.0)
    assert cache_key("/a.mp4", 10, 1.0) != cache_key("/a.mp4", 11, 1.0)


def test_visible_probe_window_adds_overscan_and_clamps():
    assert PROBE_CONCURRENCY == 10
    assert DURATION_OVERSCAN == 30
    assert visible_probe_window(0, 0, 0) == (0, 0)
    assert visible_probe_window(100, 10, 20, overscan=30) == (0, 51)
    assert visible_probe_window(100, 50, 60, overscan=30) == (20, 91)
    assert visible_probe_window(40, 0, 5, overscan=30) == (0, 36)
    assert visible_probe_window(100, -1, -1, overscan=30) == (0, 30)
    assert visible_probe_window(100, 60, 50, overscan=10) == (40, 71)


def test_browse_column_order():
    assert BROWSE_COLUMNS == ("Name", "Created", "Size", "Length", "Resolution", "Bitrate")
    js = Path("app/static/app.js").read_text(encoding="utf-8")
    assert "Modified" not in js
    headers = [
        'data-sort="name">Name',
        'data-sort="birthtime">Created',
        'data-sort="size">Size',
        'data-sort="duration">Length',
        'data-sort="resolution">Resolution',
        'data-sort="bitrate">Bitrate',
    ]
    positions = [js.index(header) for header in headers]
    assert positions == sorted(positions)

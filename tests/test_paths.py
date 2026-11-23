import sys
from pathlib import Path

import pytest

from app.paths import (
    PathError,
    is_allowed_path,
    list_dir,
    normalize_absolute,
    path_is_writable_dir,
    validate_output_file,
)


def test_normalize_requires_absolute():
    with pytest.raises(PathError):
        normalize_absolute("Movies/clip.mov")
    assert normalize_absolute("/Volumes/Share/a.mov") == Path("/Volumes/Share/a.mov")
    assert str(normalize_absolute("~/clip.mov")).startswith("/")


def test_allowed_paths_include_users_and_volumes():
    assert is_allowed_path(Path("/Users/someone/Movies/a.mov"))
    assert is_allowed_path(Path("/Volumes/NAS/media"))
    assert not is_allowed_path(Path("/etc/passwd"))
    assert not is_allowed_path(Path("/System/Library"))


def test_writable_check(tmp_path):
    ok, message = path_is_writable_dir(tmp_path)
    assert ok, message
    missing = tmp_path / "nope"
    ok, message = path_is_writable_dir(missing)
    assert not ok
    assert "does not exist" in message


def test_list_dir_tmp(tmp_path, monkeypatch):
    (tmp_path / "folder").mkdir()
    (tmp_path / "clip.mov").write_bytes(b"x")
    (tmp_path / "notes.txt").write_text("nope")
    monkeypatch.setattr("app.paths.allowed_roots", lambda: [tmp_path])
    listing = list_dir(str(tmp_path), videos_only=True)
    names = {entry["name"].rstrip("/") for entry in listing["entries"]}
    assert "folder" in names
    assert "clip.mov" in names
    assert "notes.txt" not in names
    clip = next(entry for entry in listing["entries"] if entry["name"] == "clip.mov")
    folder = next(entry for entry in listing["entries"] if entry["type"] == "dir")
    assert clip["size"] == 1
    assert clip["is_media"] is True
    assert clip["duration"] is None
    assert isinstance(clip["mtime"], float) and clip["mtime"] > 0
    assert "birthtime" in clip
    assert folder["size"] is None
    assert isinstance(folder["mtime"], float) and folder["mtime"] > 0
    if sys.platform == "darwin":
        assert clip["birthtime"] is not None and clip["birthtime"] > 0
        assert folder["birthtime"] is not None and folder["birthtime"] > 0


def test_list_dir_shortcuts_include_time_fields():
    listing = list_dir("")
    assert listing["entries"]
    for entry in listing["entries"]:
        assert "mtime" in entry
        assert "birthtime" in entry
        assert entry["mtime"] is None
        assert entry["size"] is None


def test_validate_output_appends_mp4(tmp_path, monkeypatch):
    monkeypatch.setattr("app.paths.allowed_roots", lambda: [tmp_path])
    dest = tmp_path / "export"
    dest.mkdir()
    out = validate_output_file(str(dest / "result"), str(tmp_path / "in.mov"))
    assert out == dest / "result.mp4"
    assert out.parent == dest

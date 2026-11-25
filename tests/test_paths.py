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
from app.platform.macos import MacOSPlatform
from app.platform.windows import WindowsPlatform


def test_normalize_requires_absolute():
    with pytest.raises(PathError):
        normalize_absolute("Movies/clip.mov")
    assert normalize_absolute("/Volumes/Share/a.mov") == Path("/Volumes/Share/a.mov")
    expanded = str(normalize_absolute("~/clip.mov"))
    assert Path(expanded).is_absolute()


def test_allowed_paths_macos_style(monkeypatch):
    monkeypatch.setattr("app.paths.get_platform", lambda: MacOSPlatform())
    assert is_allowed_path(Path("/Users/someone/Movies/a.mov"))
    assert is_allowed_path(Path("/Volumes/NAS/media"))
    assert not is_allowed_path(Path("/etc/passwd"))
    assert not is_allowed_path(Path("/System/Library"))


def test_allowed_paths_windows_style(monkeypatch, tmp_path):
    class FakeWindows(WindowsPlatform):
        def allowed_roots(self):
            return [tmp_path, Path("C:/")]

        def shortcuts(self):
            return [
                {"name": "Home", "path": str(tmp_path)},
                {"name": "Drive C:", "path": "C:/"},
            ]

    monkeypatch.setattr("app.paths.get_platform", lambda: FakeWindows())
    assert is_allowed_path(tmp_path / "Videos" / "a.mov")
    assert is_allowed_path(Path("C:/Users/me/clip.mov"))
    assert not is_allowed_path(Path("D:/secret/file.mov"))


def test_windows_normalize_drive_letter():
    if sys.platform != "win32":
        pytest.skip("Windows drive-letter absolute paths require win32 pathlib")
    path = normalize_absolute(r"C:\Videos\clip.mov")
    assert path.is_absolute()
    assert str(path).lower().startswith("c:")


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


def test_macos_shortcuts():
    items = MacOSPlatform().shortcuts()
    names = {item["name"] for item in items}
    assert "Home" in names
    assert any("Volumes" in name for name in names)


def test_windows_shortcuts_include_home():
    # Exercise shortcuts() which calls _fixed_drives (empty off win32).
    items = WindowsPlatform().shortcuts()
    assert items[0]["name"] == "Home"
    assert items[0]["path"]

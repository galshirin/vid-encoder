from app import resources


def test_vendor_ffmpeg_arch_names_x64_aliases():
    names = resources.vendor_ffmpeg_arch_names("AMD64")
    assert names[0] == "AMD64"
    assert "x86_64" in names
    assert "x64" in names

    names = resources.vendor_ffmpeg_arch_names("x86_64")
    assert "AMD64" in names
    assert "x86_64" in names


def test_vendor_ffmpeg_arch_names_arm_aliases():
    names = resources.vendor_ffmpeg_arch_names("ARM64")
    assert names[0] == "ARM64"
    assert "arm64" in names

    names = resources.vendor_ffmpeg_arch_names("aarch64")
    assert "ARM64" in names
    assert "arm64" in names


def test_bundled_ffmpeg_dirs_includes_windows_vendor(tmp_path, monkeypatch):
    packaging = tmp_path / "packaging"
    vendor = packaging / "windows" / "vendor" / "ffmpeg" / "AMD64"
    vendor.mkdir(parents=True)
    (vendor / "ffmpeg.exe").write_bytes(b"x")

    monkeypatch.setattr(resources, "mac_app_contents", lambda: None)
    monkeypatch.setattr(resources, "meipass_dir", lambda: None)
    monkeypatch.setattr(resources, "packaging_dir", lambda: packaging)
    monkeypatch.setattr(resources, "vendor_ffmpeg_arch_names", lambda: ("AMD64", "x86_64"))

    dirs = resources.bundled_ffmpeg_dirs()
    assert str(vendor) in dirs


def test_bundled_ffmpeg_dirs_prefers_frozen_bin(tmp_path, monkeypatch):
    frozen = tmp_path / "_internal"
    bin_dir = frozen / "bin"
    bin_dir.mkdir(parents=True)
    packaging = tmp_path / "empty-packaging"
    packaging.mkdir()

    monkeypatch.setattr(resources, "mac_app_contents", lambda: None)
    monkeypatch.setattr(resources, "meipass_dir", lambda: frozen)
    monkeypatch.setattr(resources, "packaging_dir", lambda: packaging)
    monkeypatch.setattr(resources, "vendor_ffmpeg_arch_names", lambda: ())

    dirs = resources.bundled_ffmpeg_dirs()
    assert str(bin_dir) in dirs

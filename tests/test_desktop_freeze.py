from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

from app.desktop import _clear_zone_identifier, _prepare_windows_frozen_webview


@pytest.mark.skipif(sys.platform != "win32", reason="Zone.Identifier is Windows-only")
def test_clear_zone_identifier_removes_motw(tmp_path: Path) -> None:
    target = tmp_path / "Python.Runtime.dll"
    target.write_bytes(b"fake")
    ads = f"{target}:Zone.Identifier"
    # Writing via open() on the ADS path creates the alternate stream.
    with open(ads, "w", encoding="utf-8") as handle:
        handle.write("[ZoneTransfer]\nZoneId=3\n")
    with open(ads, encoding="utf-8") as handle:
        assert "ZoneId=3" in handle.read()
    _clear_zone_identifier(target)
    with pytest.raises(OSError):
        open(ads, encoding="utf-8")


def test_prepare_windows_frozen_webview_sets_pydll(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    if sys.platform != "win32":
        pytest.skip("Windows-only helper behavior")
    dll = tmp_path / f"python{sys.version_info.major}{sys.version_info.minor}.dll"
    dll.write_bytes(b"x")
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    monkeypatch.delenv("PYTHONNET_PYDLL", raising=False)
    _prepare_windows_frozen_webview()
    assert Path(os.environ["PYTHONNET_PYDLL"]) == dll.resolve()

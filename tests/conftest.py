from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def isolated_history(tmp_path, monkeypatch):
    monkeypatch.setenv("VID_ENCODER_DATA_DIR", str(tmp_path / "vid-encoder-data"))

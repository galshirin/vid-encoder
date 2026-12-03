import subprocess
import sys

from app import procutil


def test_hidden_run_kwargs_windows(monkeypatch):
    monkeypatch.setattr(procutil.sys, "platform", "win32")
    kwargs = procutil.hidden_run_kwargs()
    assert kwargs.get("creationflags") == subprocess.CREATE_NO_WINDOW


def test_hidden_run_kwargs_non_windows(monkeypatch):
    monkeypatch.setattr(procutil.sys, "platform", "darwin")
    assert procutil.hidden_run_kwargs() == {}


def test_run_merges_flags(monkeypatch):
    monkeypatch.setattr(procutil.sys, "platform", "win32")
    captured = {}

    def fake_run(args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs
        return subprocess.CompletedProcess(args, 0)

    monkeypatch.setattr(procutil.subprocess, "run", fake_run)
    procutil.run(["ffprobe", "-version"], capture_output=True, timeout=1)
    assert captured["args"] == ["ffprobe", "-version"]
    assert captured["kwargs"]["creationflags"] == subprocess.CREATE_NO_WINDOW
    assert captured["kwargs"]["capture_output"] is True

from __future__ import annotations

from pathlib import Path
from typing import Protocol, runtime_checkable


class PickerError(Exception):
    """Raised by native file dialogs (including user cancel)."""


@runtime_checkable
class PlatformAdapter(Protocol):
    name: str

    def allowed_roots(self) -> list[Path]:
        ...

    def shortcuts(self) -> list[dict[str, str]]:
        ...

    def pick_open_file(self) -> str:
        ...

    def pick_save_file(self, default_name: str = "video_encoded.mp4") -> str:
        ...

    def pick_folder(self) -> str:
        ...

    def ffmpeg_extra_bin_dirs(self) -> tuple[str, ...]:
        ...

    def ffmpeg_install_hint(self) -> str:
        ...

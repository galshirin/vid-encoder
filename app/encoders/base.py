from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Optional, Protocol, runtime_checkable


@dataclass(frozen=True)
class CodecChoice:
    id: str
    label: str
    encoder: str
    family: str
    codec: str
    hardware: bool
    disclaimer: Optional[str] = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@runtime_checkable
class EncoderBackend(Protocol):
    family: str
    hardware: bool

    def codec_choices(self, available_encoders: set[str]) -> list[CodecChoice]:
        ...

    def build_video_args(
        self,
        *,
        codec: str,
        profile: str,
        preset: str,
    ) -> list[str]:
        ...

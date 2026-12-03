from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator

# Codec field accepts CodecChoice.id (e.g. hevc_videotoolbox, libx264) or legacy h264/hevc.
Preset = Literal["speed", "balanced", "quality"]
ResolutionMode = Literal["original", "pixels", "factor"]
JobStatus = Literal["queued", "running", "done", "failed", "cancelled"]


class ResolutionSpec(BaseModel):
    mode: ResolutionMode = "original"
    max_width: Optional[int] = Field(default=None, ge=2, le=15360)
    max_height: Optional[int] = Field(default=None, ge=2, le=8640)
    scale_factor: Optional[float] = Field(default=None, gt=0.05, le=2.0)


class JobCreate(BaseModel):
    input_path: str
    output_path: str
    codec: str = "hevc"
    profile: Optional[str] = None
    preset: Preset = "speed"
    resolution: ResolutionSpec = Field(default_factory=ResolutionSpec)

    @field_validator("input_path", "output_path")
    @classmethod
    def strip_paths(cls, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise ValueError("Path is required")
        return value

    @field_validator("codec")
    @classmethod
    def strip_codec(cls, value: str) -> str:
        value = (value or "").strip()
        if not value:
            raise ValueError("Codec is required")
        return value


class PathBody(BaseModel):
    path: str

    @field_validator("path")
    @classmethod
    def strip_path(cls, value: str) -> str:
        return (value or "").strip()


class PickSaveBody(BaseModel):
    default_name: str = "video_encoded.mp4"


class DurationFile(BaseModel):
    path: str
    size: Optional[int] = None
    mtime: Optional[float] = None

    @field_validator("path")
    @classmethod
    def strip_duration_path(cls, value: str) -> str:
        return (value or "").strip()


class DurationRequest(BaseModel):
    files: list[DurationFile] = Field(default_factory=list, max_length=64)


class SettingsUpdate(BaseModel):
    lan: Optional[bool] = None
    port: Optional[int] = Field(default=None, ge=1, le=65535)


class JobPublic(BaseModel):
    id: str
    status: JobStatus
    input_path: str
    output_path: str
    codec: str
    profile: str
    preset: Preset
    resolution: ResolutionSpec
    created_at: str
    started_at: Optional[str] = None
    finished_at: Optional[str] = None
    progress: dict[str, Any] = Field(default_factory=dict)
    probe: dict[str, Any] = Field(default_factory=dict)
    error: Optional[str] = None
    ffmpeg_cmd: list[str] = Field(default_factory=list)
    queue_position: Optional[int] = None
    codec_label: Optional[str] = None
    encoder_family: Optional[str] = None

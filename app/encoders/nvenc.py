from __future__ import annotations

from app.encoders.base import CodecChoice
from app.encoders.quality import NVENC_PRESETS

H264_ENCODER = "h264_nvenc"
HEVC_ENCODER = "hevc_nvenc"

H264_PROFILES = ("baseline", "main", "high")
HEVC_PROFILES = ("main", "main10")


class NvencBackend:
    family = "nvenc"
    hardware = True

    def codec_choices(self, available_encoders: set[str]) -> list[CodecChoice]:
        choices: list[CodecChoice] = []
        if H264_ENCODER in available_encoders:
            choices.append(
                CodecChoice(
                    id="h264_nvenc",
                    label="H.264 (NVIDIA NVENC)",
                    encoder=H264_ENCODER,
                    family=self.family,
                    codec="h264",
                    hardware=True,
                )
            )
        if HEVC_ENCODER in available_encoders:
            choices.append(
                CodecChoice(
                    id="hevc_nvenc",
                    label="H.265 (NVIDIA NVENC)",
                    encoder=HEVC_ENCODER,
                    family=self.family,
                    codec="hevc",
                    hardware=True,
                )
            )
        return choices

    def build_video_args(self, *, codec: str, profile: str, preset: str) -> list[str]:
        knobs = NVENC_PRESETS.get(preset) or NVENC_PRESETS["speed"]
        encoder = H264_ENCODER if codec == "h264" else HEVC_ENCODER
        args = [
            "-c:v",
            encoder,
            "-profile:v",
            profile,
            "-preset",
            str(knobs["preset"]),
            "-rc",
            "vbr",
            "-cq",
            str(knobs["cq"]),
            "-b:v",
            "0",
        ]
        if codec == "hevc":
            args += ["-tag:v", "hvc1"]
            if profile == "main10":
                args += ["-pix_fmt", "p010le"]
        return args

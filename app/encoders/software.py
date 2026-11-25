from __future__ import annotations

from app.encoders.base import CodecChoice
from app.encoders.quality import SOFTWARE_PRESETS

H264_ENCODER = "libx264"
HEVC_ENCODER = "libx265"

SOFTWARE_DISCLAIMER = "Software encode — not hardware accelerated; usually slower."

H264_PROFILES = ("baseline", "main", "high")
HEVC_PROFILES = ("main", "main10")


class SoftwareBackend:
    family = "software"
    hardware = False

    def codec_choices(self, available_encoders: set[str]) -> list[CodecChoice]:
        choices: list[CodecChoice] = []
        if H264_ENCODER in available_encoders:
            choices.append(
                CodecChoice(
                    id="libx264",
                    label="H.264 (software)",
                    encoder=H264_ENCODER,
                    family=self.family,
                    codec="h264",
                    hardware=False,
                    disclaimer=SOFTWARE_DISCLAIMER,
                )
            )
        if HEVC_ENCODER in available_encoders:
            choices.append(
                CodecChoice(
                    id="libx265",
                    label="H.265 (software)",
                    encoder=HEVC_ENCODER,
                    family=self.family,
                    codec="hevc",
                    hardware=False,
                    disclaimer=SOFTWARE_DISCLAIMER,
                )
            )
        return choices

    def build_video_args(self, *, codec: str, profile: str, preset: str) -> list[str]:
        knobs = SOFTWARE_PRESETS.get(preset) or SOFTWARE_PRESETS["speed"]
        encoder = H264_ENCODER if codec == "h264" else HEVC_ENCODER
        args = [
            "-c:v",
            encoder,
            "-profile:v",
            profile,
            "-preset",
            str(knobs["preset"]),
            "-crf",
            str(knobs["crf"]),
        ]
        if codec == "hevc":
            args += ["-tag:v", "hvc1"]
            if profile == "main10":
                args += ["-pix_fmt", "yuv420p10le"]
        return args

from __future__ import annotations

from app.encoders.base import CodecChoice
from app.encoders.quality import VIDEOTOOLBOX_PRESETS

H264_ENCODER = "h264_videotoolbox"
HEVC_ENCODER = "hevc_videotoolbox"

H264_PROFILES = ("baseline", "main", "high")
HEVC_PROFILES = ("main", "main10")


class VideoToolboxBackend:
    family = "videotoolbox"
    hardware = True

    def codec_choices(self, available_encoders: set[str]) -> list[CodecChoice]:
        choices: list[CodecChoice] = []
        if H264_ENCODER in available_encoders:
            choices.append(
                CodecChoice(
                    id="h264_videotoolbox",
                    label="H.264 (VideoToolbox)",
                    encoder=H264_ENCODER,
                    family=self.family,
                    codec="h264",
                    hardware=True,
                )
            )
        if HEVC_ENCODER in available_encoders:
            choices.append(
                CodecChoice(
                    id="hevc_videotoolbox",
                    label="H.265 (VideoToolbox)",
                    encoder=HEVC_ENCODER,
                    family=self.family,
                    codec="hevc",
                    hardware=True,
                )
            )
        return choices

    def build_video_args(self, *, codec: str, profile: str, preset: str) -> list[str]:
        knobs = VIDEOTOOLBOX_PRESETS.get(preset) or VIDEOTOOLBOX_PRESETS["speed"]
        encoder = H264_ENCODER if codec == "h264" else HEVC_ENCODER
        args = [
            "-c:v",
            encoder,
            "-profile:v",
            profile,
            "-q:v",
            str(knobs["q"]),
            "-realtime",
            "1" if knobs["realtime"] else "0",
            "-prio_speed",
            "1" if knobs["prio_speed"] else "0",
        ]
        if codec == "hevc":
            args += ["-tag:v", "hvc1"]
            if profile == "main10":
                args += ["-pix_fmt", "p010le"]
        return args

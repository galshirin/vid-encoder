from __future__ import annotations

import subprocess
from typing import Optional

from app.encoders.base import CodecChoice, EncoderBackend
from app.encoders.nvenc import NvencBackend
from app.encoders.software import SoftwareBackend
from app.encoders.videotoolbox import VideoToolboxBackend
from app.procutil import run as run_hidden

_encoder_cache: dict[str, set[str]] = {}

# Prefer hardware HEVC, then hardware H.264, then software HEVC/H.264.
_DEFAULT_ORDER = (
    "hevc_videotoolbox",
    "hevc_nvenc",
    "h264_videotoolbox",
    "h264_nvenc",
    "libx265",
    "libx264",
)

FAMILY_LABELS = {
    "videotoolbox": "VideoToolbox",
    "nvenc": "NVIDIA NVENC",
    "software": "Software",
}


def clear_encoder_cache() -> None:
    _encoder_cache.clear()


def _backends_for_platform(platform_name: str) -> list[EncoderBackend]:
    # Always include software when present. Hardware backends are OS-gated.
    backends: list[EncoderBackend] = []
    if platform_name == "macos":
        backends.append(VideoToolboxBackend())
    elif platform_name == "windows":
        backends.append(NvencBackend())
    else:
        # Linux / unknown: software only (no QSV/AMF yet).
        pass
    backends.append(SoftwareBackend())
    return backends


def get_encoder_names(ffmpeg_bin: str, *, force: bool = False) -> set[str]:
    if not force and ffmpeg_bin in _encoder_cache:
        return _encoder_cache[ffmpeg_bin]
    found: set[str] = set()
    try:
        result = run_hidden(
            [ffmpeg_bin, "-hide_banner", "-encoders"],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        _encoder_cache[ffmpeg_bin] = found
        return found
    interesting = {
        "h264_videotoolbox",
        "hevc_videotoolbox",
        "h264_nvenc",
        "hevc_nvenc",
        "libx264",
        "libx265",
    }
    for line in (result.stdout or "").splitlines():
        # Encoder lines look like: " V..... h264_videotoolbox ..."
        parts = line.split()
        for part in parts:
            if part in interesting:
                found.add(part)
                break
    _encoder_cache[ffmpeg_bin] = found
    return found


def available_codec_choices(
    ffmpeg_bin: Optional[str],
    *,
    platform_name: Optional[str] = None,
    available_encoders: Optional[set[str]] = None,
) -> list[CodecChoice]:
    from app.platform.detect import get_platform

    plat = platform_name or get_platform().name
    if available_encoders is None:
        if not ffmpeg_bin:
            return []
        available_encoders = get_encoder_names(ffmpeg_bin)
    choices: list[CodecChoice] = []
    for backend in _backends_for_platform(plat):
        choices.extend(backend.codec_choices(available_encoders))
    return choices


def _all_known_choices() -> list[CodecChoice]:
    """Every known choice, ignoring platform/probe (for offline command construction)."""
    fake = {
        "h264_videotoolbox",
        "hevc_videotoolbox",
        "h264_nvenc",
        "hevc_nvenc",
        "libx264",
        "libx265",
    }
    out: list[CodecChoice] = []
    out.extend(VideoToolboxBackend().codec_choices(fake))
    out.extend(NvencBackend().codec_choices(fake))
    out.extend(SoftwareBackend().codec_choices(fake))
    return out


def resolve_choice(
    choice_id: str,
    choices: Optional[list[CodecChoice]] = None,
    *,
    ffmpeg_bin: Optional[str] = None,
) -> CodecChoice:
    from app.ffmpeg import FFmpegError

    pool = choices if choices is not None else available_codec_choices(ffmpeg_bin)
    for choice in pool:
        if choice.id == choice_id:
            return choice
    # Explicit encoder ids can be resolved offline (tests / preview without probe).
    for choice in _all_known_choices():
        if choice.id == choice_id:
            return choice
    # Backward-compatible aliases from the old h264/hevc API.
    if choice_id in {"h264", "hevc"}:
        for preferred in _DEFAULT_ORDER:
            for choice in pool:
                if choice.codec == choice_id and choice.id == preferred:
                    return choice
        for choice in pool:
            if choice.codec == choice_id:
                return choice
        # Last resort for unit tests that still pass codec="hevc" without a probe.
        alias = "hevc_videotoolbox" if choice_id == "hevc" else "h264_videotoolbox"
        for choice in _all_known_choices():
            if choice.id == alias:
                return choice
    raise FFmpegError(f"Codec choice not available: {choice_id}")


def default_choice_id(choices: list[CodecChoice]) -> Optional[str]:
    if not choices:
        return None
    by_id = {c.id: c for c in choices}
    for preferred in _DEFAULT_ORDER:
        if preferred in by_id:
            return preferred
    return choices[0].id


def backend_for_family(family: str) -> EncoderBackend:
    if family == "videotoolbox":
        return VideoToolboxBackend()
    if family == "nvenc":
        return NvencBackend()
    if family == "software":
        return SoftwareBackend()
    raise KeyError(family)


def default_profile(codec: str, family: str, profile: Optional[str]) -> str:
    if codec == "hevc":
        if family == "software":
            from app.encoders.software import HEVC_PROFILES as allowed

            fallback = "main"
        elif family == "nvenc":
            from app.encoders.nvenc import HEVC_PROFILES as allowed

            fallback = "main"
        else:
            from app.encoders.videotoolbox import HEVC_PROFILES as allowed

            fallback = "main"
    else:
        if family == "software":
            from app.encoders.software import H264_PROFILES as allowed

            fallback = "high"
        elif family == "nvenc":
            from app.encoders.nvenc import H264_PROFILES as allowed

            fallback = "high"
        else:
            from app.encoders.videotoolbox import H264_PROFILES as allowed

            fallback = "high"
    if profile and profile in allowed:
        return profile
    return fallback


def family_banner_label(choices: list[CodecChoice]) -> Optional[str]:
    families = []
    for choice in choices:
        label = FAMILY_LABELS.get(choice.family, choice.family)
        if label not in families:
            families.append(label)
    if not families:
        return None
    return " / ".join(families)

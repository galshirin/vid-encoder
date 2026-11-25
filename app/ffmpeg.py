from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

from app.encoders.probe import (
    available_codec_choices,
    backend_for_family,
    default_choice_id,
    default_profile,
    family_banner_label,
    get_encoder_names,
    resolve_choice,
)
from app.encoders.quality import UI_PRESETS, ui_presets_for_family
from app.platform.detect import get_platform

# Re-exports used by tests / callers that still import encoder names.
from app.encoders.videotoolbox import (  # noqa: F401
    H264_ENCODER,
    HEVC_ENCODER,
    H264_PROFILES,
    HEVC_PROFILES,
)

# Backward-compatible PRESETS shape for VideoToolbox-focused tests.
PRESETS: dict[str, dict[str, Any]] = {
    "speed": {
        "label": "Speed",
        "q": 55,
        "realtime": True,
        "prio_speed": True,
        "blurb": "Default. Faster encode, larger files. Uses -q:v 55 -realtime 1 -prio_speed 1.",
    },
    "balanced": {
        "label": "Balanced",
        "q": 65,
        "realtime": False,
        "prio_speed": False,
        "blurb": "Uses -q:v 65 without realtime/speed hints.",
    },
    "quality": {
        "label": "Quality",
        "q": 80,
        "realtime": False,
        "prio_speed": False,
        "blurb": "Slower, cleaner picture. Uses -q:v 80.",
    },
}

DEFAULTS = {
    "codec": "hevc_videotoolbox",
    "preset": "speed",
    "h264_profile": "high",
    "hevc_profile": "main",
    "resolution_mode": "original",
}


class FFmpegError(RuntimeError):
    pass


def _which(name: str) -> Optional[str]:
    found = shutil.which(name)
    if found:
        return found
    # Windows: also try name.exe via which (shutil.which already does on win32).
    for directory in get_platform().ffmpeg_extra_bin_dirs():
        for candidate_name in (name, f"{name}.exe"):
            candidate = Path(directory) / candidate_name
            try:
                if candidate.is_file() and os.access(candidate, os.X_OK):
                    return str(candidate)
            except OSError:
                continue
            # On Windows, X_OK is often true for existing files; also accept is_file.
            if candidate.is_file():
                return str(candidate)
    return None


def find_ffmpeg() -> Optional[str]:
    return _which("ffmpeg")


def find_ffprobe() -> Optional[str]:
    return _which("ffprobe")


def ffmpeg_version(ffmpeg_bin: str) -> str:
    try:
        result = subprocess.run(
            [ffmpeg_bin, "-version"],
            capture_output=True,
            text=True,
            timeout=8,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise FFmpegError(f"Could not run ffmpeg: {exc}") from exc
    line = (result.stdout or result.stderr or "").splitlines()
    return line[0] if line else "ffmpeg (unknown version)"


def list_videotoolbox_encoders(ffmpeg_bin: str) -> list[str]:
    """Legacy helper: VideoToolbox encoders present in this ffmpeg build."""
    names = get_encoder_names(ffmpeg_bin)
    found = []
    if H264_ENCODER in names:
        found.append(H264_ENCODER)
    if HEVC_ENCODER in names:
        found.append(HEVC_ENCODER)
    return found


def runtime_status() -> dict[str, Any]:
    platform = get_platform()
    ffmpeg_bin = find_ffmpeg()
    ffprobe_bin = find_ffprobe()
    encoders: list[str] = []
    choices = []
    version = None
    error = None
    backend_label = None

    if not ffmpeg_bin or not ffprobe_bin:
        error = platform.ffmpeg_install_hint()
    else:
        try:
            version = ffmpeg_version(ffmpeg_bin)
            encoders = sorted(get_encoder_names(ffmpeg_bin))
            choices = available_codec_choices(ffmpeg_bin, platform_name=platform.name)
            backend_label = family_banner_label(choices)
            if not choices:
                error = (
                    f"No usable encoders found in this ffmpeg build "
                    f"(need hardware and/or libx264/libx265). {platform.ffmpeg_install_hint()}"
                )
        except FFmpegError as exc:
            error = str(exc)

    default_id = default_choice_id(choices) or DEFAULTS["codec"]
    default_family = "videotoolbox"
    for choice in choices:
        if choice.id == default_id:
            default_family = choice.family
            break

    presets = ui_presets_for_family(default_family)
    # Keep q/realtime keys in status for older clients when VideoToolbox is default.
    if default_family == "videotoolbox":
        for key, legacy in PRESETS.items():
            if key in presets:
                presets[key] = {**presets[key], **{k: legacy[k] for k in ("q", "realtime", "prio_speed")}}

    families = sorted({c.family for c in choices}) or [default_family]
    presets_by_family = {family: ui_presets_for_family(family) for family in families}

    return {
        "platform": platform.name,
        "backend_label": backend_label,
        "ffmpeg": {
            "found": bool(ffmpeg_bin),
            "path": ffmpeg_bin,
            "version": version,
            "encoders": encoders,
        },
        "ffprobe": {
            "found": bool(ffprobe_bin),
            "path": ffprobe_bin,
        },
        "error": error,
        "codecs": [c.to_dict() for c in choices],
        "defaults": {
            **DEFAULTS,
            "codec": default_id,
        },
        "presets": presets,
        "presets_by_family": presets_by_family,
        "ui_presets": UI_PRESETS,
        "profiles": {"h264": list(H264_PROFILES), "hevc": list(HEVC_PROFILES)},
    }


def default_output_path(input_path: str, dest_dir: Optional[str] = None) -> str:
    source = Path(input_path)
    name = f"{source.stem}_encoded.mp4"
    folder = Path(dest_dir) if dest_dir else source.parent
    if folder.suffix.lower() == ".mp4" and not folder.is_dir():
        folder = folder.parent
    return str(folder / name)


def output_path_for_input(input_path: str, current_output: Optional[str] = None) -> str:
    """Keep the current output directory; replace the basename from the new input stem."""
    dest_dir = None
    current = (current_output or "").strip()
    if current:
        dest_dir = str(Path(current).parent)
        if dest_dir in {".", ""}:
            dest_dir = None
    return default_output_path(input_path, dest_dir)


def even_floor(value: float) -> int:
    if value <= 0 or math.isnan(value) or math.isinf(value):
        return 0
    n = int(math.floor(value + 1e-9))
    return n - (n % 2)


_WHOLE_PIXEL_EPS = 1e-6


def is_whole_pixel(value: float) -> bool:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return False
    if math.isnan(number) or math.isinf(number):
        return False
    return abs(number - round(number)) < _WHOLE_PIXEL_EPS


def aspect_preserving_size(
    orig_w: int,
    orig_h: int,
    mode: str = "original",
    max_width: Optional[int] = None,
    max_height: Optional[int] = None,
    scale_factor: Optional[float] = None,
) -> Optional[tuple[float, float]]:
    """Unrounded aspect-preserving target size (may be fractional)."""
    try:
        ow, oh = int(orig_w), int(orig_h)
    except (TypeError, ValueError):
        return None
    if ow <= 0 or oh <= 0:
        return None
    if mode == "original" or not mode:
        return (float(ow), float(oh))
    if mode == "factor":
        if scale_factor is None:
            return None
        try:
            factor = float(scale_factor)
        except (TypeError, ValueError):
            return None
        if factor <= 0:
            return None
        return (ow * factor, oh * factor)
    if mode == "pixels":
        if max_width is None and max_height is None:
            return (float(ow), float(oh))
        if max_width is not None and max_height is not None:
            box_w = min(ow, int(max_width))
            box_h = min(oh, int(max_height))
            if box_w / ow > box_h / oh:
                return (ow * box_h / oh, float(box_h))
            return (float(box_w), oh * box_w / ow)
        if max_width is not None:
            out_w = min(ow, int(max_width))
            return (float(out_w), oh * out_w / ow)
        out_h = min(oh, int(max_height))
        return (ow * out_h / oh, float(out_h))
    return None


def scaled_output_size(
    orig_w: int,
    orig_h: int,
    mode: str = "original",
    max_width: Optional[int] = None,
    max_height: Optional[int] = None,
    scale_factor: Optional[float] = None,
) -> Optional[tuple[int, int]]:
    """Output WxH after the same even-dimension rounding as scale_filter()."""
    exact = aspect_preserving_size(orig_w, orig_h, mode, max_width, max_height, scale_factor)
    if exact is None:
        return None
    out_w, out_h = exact
    if mode == "original" or not mode:
        return (int(out_w), int(out_h))
    if mode == "pixels" and max_width is None and max_height is None:
        return (int(out_w), int(out_h))
    if mode == "pixels" and max_width is not None and max_height is None:
        return (int(out_w), even_floor(out_h))
    if mode == "pixels" and max_height is not None and max_width is None:
        return (even_floor(out_w), int(out_h))
    return (even_floor(out_w), even_floor(out_h))


def needs_scale_rounding_warning(
    orig_w: Optional[int],
    orig_h: Optional[int],
    mode: str,
    max_width: Optional[int] = None,
    max_height: Optional[int] = None,
    scale_factor: Optional[float] = None,
) -> bool:
    """Warn when the aspect-preserving size is not whole pixels, or even-rounding changes it."""
    if mode not in {"pixels", "factor"}:
        return False
    if mode == "pixels" and max_width is None and max_height is None:
        return False
    if orig_w is None or orig_h is None:
        return False
    exact = aspect_preserving_size(orig_w, orig_h, mode, max_width, max_height, scale_factor)
    if not exact:
        return False
    exact_w, exact_h = exact
    if not is_whole_pixel(exact_w) or not is_whole_pixel(exact_h):
        return True
    intended = (int(round(exact_w)), int(round(exact_h)))
    actual = scaled_output_size(orig_w, orig_h, mode, max_width, max_height, scale_factor)
    if not actual or not actual[0] or not actual[1]:
        return False
    return actual != intended


def resolve_output_path(input_path: str, output_path: str) -> Path:
    out = Path(output_path).expanduser()
    if out.exists() and out.is_dir():
        return Path(default_output_path(input_path, str(out)))
    if out.suffix.lower() != ".mp4":
        out = out.with_suffix(".mp4")
    return out


def _aspect(width: int, height: int, reported: Optional[str]) -> str:
    if reported and reported not in {"0:1", "N/A", "0/0"}:
        return reported
    if width <= 0 or height <= 0:
        return "?"
    g = math.gcd(width, height)
    return f"{width // g}:{height // g}"


def _fps(value: Optional[str]) -> Optional[str]:
    if not value or value in {"0/0", "N/A"}:
        return None
    if "/" in value:
        num, den = value.split("/", 1)
        try:
            n, d = float(num), float(den)
            if d:
                fps = n / d
                return str(int(fps)) if fps.is_integer() else f"{fps:.3f}".rstrip("0").rstrip(".")
        except ValueError:
            return value
    return value


def probe(input_path: str, ffprobe_bin: Optional[str] = None) -> dict[str, Any]:
    binary = ffprobe_bin or find_ffprobe()
    if not binary:
        raise FFmpegError(get_platform().ffmpeg_install_hint())
    path = Path(input_path)
    if not path.is_file():
        raise FFmpegError(f"Input file not found: {input_path}")
    try:
        result = subprocess.run(
            [
                binary,
                "-v",
                "error",
                "-print_format",
                "json",
                "-show_format",
                "-show_streams",
                str(path),
            ],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise FFmpegError("ffprobe timed out while reading the file") from exc
    except OSError as exc:
        raise FFmpegError(f"Could not run ffprobe: {exc}") from exc
    if result.returncode != 0:
        err = (result.stderr or result.stdout or "ffprobe failed").strip()
        raise FFmpegError(err)
    try:
        data = json.loads(result.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise FFmpegError("ffprobe returned invalid JSON") from exc

    streams = data.get("streams") or []
    fmt = data.get("format") or {}
    video = next((s for s in streams if s.get("codec_type") == "video"), None)
    audio = next((s for s in streams if s.get("codec_type") == "audio"), None)
    if not video:
        raise FFmpegError("No video stream found in the input file")

    width = int(video.get("width") or 0)
    height = int(video.get("height") or 0)
    duration = None
    raw_duration = fmt.get("duration") or video.get("duration")
    if raw_duration not in (None, "N/A"):
        try:
            duration = float(raw_duration)
        except (TypeError, ValueError):
            duration = None

    size_bytes = None
    try:
        size_bytes = int(fmt.get("size") or path.stat().st_size)
    except (TypeError, ValueError, OSError):
        size_bytes = None

    return {
        "duration": duration,
        "duration_label": format_duration(duration),
        "width": width,
        "height": height,
        "aspect": _aspect(width, height, video.get("display_aspect_ratio")),
        "video_codec": video.get("codec_name") or "unknown",
        "fps": _fps(video.get("avg_frame_rate") or video.get("r_frame_rate")),
        "has_audio": audio is not None,
        "audio_codec": (audio or {}).get("codec_name"),
        "audio_channels": (audio or {}).get("channels"),
        "size_bytes": size_bytes,
        "format_name": fmt.get("format_name"),
    }


def format_duration(seconds: Optional[float]) -> str:
    if seconds is None or seconds < 0 or math.isnan(seconds):
        return "unknown"
    total = int(seconds)
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h:d}:{m:02d}:{s:02d}"
    return f"{m:d}:{s:02d}"


def scale_filter(
    mode: str,
    max_width: Optional[int] = None,
    max_height: Optional[int] = None,
    scale_factor: Optional[float] = None,
) -> Optional[str]:
    if mode == "original" or not mode:
        return None
    if mode == "factor":
        if scale_factor is None:
            raise FFmpegError("Scale factor is required")
        factor = float(scale_factor)
        if factor <= 0:
            raise FFmpegError("Scale factor must be greater than 0")
        text = f"{factor:.4f}".rstrip("0").rstrip(".")
        return f"scale=iw*{text}:ih*{text}:force_divisible_by=2"
    if mode == "pixels":
        width = int(max_width) if max_width else None
        height = int(max_height) if max_height else None
        if width is None and height is None:
            return None
        if width and height:
            return (
                f"scale=w='min(iw,{width})':h='min(ih,{height})'"
                ":force_original_aspect_ratio=decrease:force_divisible_by=2"
            )
        if width:
            return f"scale='min(iw,{width})':-2"
        return f"scale=-2:'min(ih,{height})'"
    raise FFmpegError(f"Unknown resolution mode: {mode}")


def build_ffmpeg_command(
    *,
    input_path: str,
    output_path: str,
    codec: str = "hevc",
    profile: Optional[str] = None,
    preset: str = "speed",
    resolution_mode: str = "original",
    max_width: Optional[int] = None,
    max_height: Optional[int] = None,
    scale_factor: Optional[float] = None,
    ffmpeg_bin: Optional[str] = None,
    available_encoders: Optional[set[str]] = None,
    platform_name: Optional[str] = None,
) -> list[str]:
    binary = ffmpeg_bin or find_ffmpeg() or "ffmpeg"
    if preset not in UI_PRESETS:
        raise FFmpegError("Unknown encoder preset")

    plat = platform_name or get_platform().name
    if available_encoders is not None:
        choices = available_codec_choices(
            None,
            platform_name=plat,
            available_encoders=available_encoders,
        )
    else:
        probed_bin = ffmpeg_bin if ffmpeg_bin and Path(ffmpeg_bin).is_file() else find_ffmpeg()
        choices = available_codec_choices(probed_bin, platform_name=plat)

    choice = resolve_choice(codec, choices)
    use_profile = default_profile(choice.codec, choice.family, profile)
    backend = backend_for_family(choice.family)
    video_args = backend.build_video_args(
        codec=choice.codec,
        profile=use_profile,
        preset=preset,
    )
    vf = scale_filter(resolution_mode, max_width, max_height, scale_factor)

    cmd: list[str] = [
        binary,
        "-hide_banner",
        "-nostdin",
        "-y",
        "-i",
        str(input_path),
        "-map",
        "0:v:0",
        "-map",
        "0:a?",
        *video_args,
    ]
    if vf:
        cmd += ["-vf", vf]
    cmd += [
        "-c:a",
        "copy",
        "-movflags",
        "+faststart",
        "-progress",
        "pipe:1",
        "-nostats",
        str(output_path),
    ]
    return cmd


def command_display(cmd: list[str]) -> str:
    parts = []
    for item in cmd:
        if any(ch.isspace() for ch in item) or item == "":
            parts.append("'" + item.replace("'", "'\\''") + "'")
        else:
            parts.append(item)
    return " ".join(parts)


@dataclass
class ProgressUpdate:
    frame: Optional[int] = None
    fps: Optional[float] = None
    out_time_us: Optional[int] = None
    out_time: Optional[str] = None
    speed: Optional[str] = None
    progress: Optional[str] = None
    percent: Optional[float] = None
    raw: Optional[dict[str, str]] = None


def parse_progress_fields(
    fields: dict[str, str],
    duration_seconds: Optional[float] = None,
) -> ProgressUpdate:
    def as_int(key: str) -> Optional[int]:
        raw = fields.get(key)
        if raw in (None, "N/A"):
            return None
        try:
            return int(float(raw))
        except ValueError:
            return None

    def as_float(key: str) -> Optional[float]:
        raw = fields.get(key)
        if raw in (None, "N/A"):
            return None
        try:
            return float(raw)
        except ValueError:
            return None

    out_time_us = as_int("out_time_us")
    if out_time_us is not None and out_time_us < 0:
        out_time_us = 0

    percent = None
    if out_time_us is not None and duration_seconds and duration_seconds > 0:
        percent = (out_time_us / 1_000_000) / duration_seconds * 100.0
        percent = max(0.0, min(100.0, percent))
        if fields.get("progress") == "end":
            percent = 100.0

    speed = fields.get("speed")
    if speed in {"N/A", ""}:
        speed = None

    out_time = fields.get("out_time")
    if out_time in {"N/A", ""}:
        out_time = None
    elif out_time and out_time.startswith("-"):
        out_time = "00:00:00"

    return ProgressUpdate(
        frame=as_int("frame"),
        fps=as_float("fps"),
        out_time_us=out_time_us,
        out_time=out_time,
        speed=speed,
        progress=fields.get("progress"),
        percent=percent,
        raw=dict(fields),
    )


def parse_progress_stream(chunk: str) -> list[dict[str, str]]:
    """Split ffmpeg -progress text into complete key/value blocks."""
    blocks: list[dict[str, str]] = []
    current: dict[str, str] = {}
    for raw_line in chunk.splitlines():
        line = raw_line.strip()
        if not line or "=" not in line:
            continue
        key, value = line.split("=", 1)
        current[key] = value
        if key == "progress":
            blocks.append(current)
            current = {}
    return blocks

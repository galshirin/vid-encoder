from __future__ import annotations

from typing import Any

# Shared UI presets. Each backend maps these onto its own knobs.
# Do NOT send VideoToolbox-only flags (-realtime / -prio_speed) to other backends.

UI_PRESETS: dict[str, dict[str, Any]] = {
    "speed": {
        "label": "Speed",
        "blurb": "Faster encode, larger files. Mapping depends on the selected encoder.",
    },
    "balanced": {
        "label": "Balanced",
        "blurb": "Middle ground between speed and file size.",
    },
    "quality": {
        "label": "Quality",
        "blurb": "Slower, cleaner picture. Smaller files for the same look.",
    },
}

# VideoToolbox: preserve existing semantics (q higher = better; realtime/prio_speed for Speed).
VIDEOTOOLBOX_PRESETS: dict[str, dict[str, Any]] = {
    "speed": {"q": 55, "realtime": True, "prio_speed": True},
    "balanced": {"q": 65, "realtime": False, "prio_speed": False},
    "quality": {"q": 80, "realtime": False, "prio_speed": False},
}

VIDEOTOOLBOX_BLURBS: dict[str, str] = {
    "speed": "Default. Faster encode, larger files. Uses -q:v 55 -realtime 1 -prio_speed 1.",
    "balanced": "Uses -q:v 65 without realtime/speed hints.",
    "quality": "Slower, cleaner picture. Uses -q:v 80.",
}

# NVENC: approximate CQ (lower = better) + p-family presets.
NVENC_PRESETS: dict[str, dict[str, Any]] = {
    "speed": {"cq": 28, "preset": "p1"},
    "balanced": {"cq": 23, "preset": "p4"},
    "quality": {"cq": 18, "preset": "p7"},
}

NVENC_BLURBS: dict[str, str] = {
    "speed": "Approximate map: NVENC -preset p1 -rc vbr -cq 28 -b:v 0.",
    "balanced": "Approximate map: NVENC -preset p4 -rc vbr -cq 23 -b:v 0.",
    "quality": "Approximate map: NVENC -preset p7 -rc vbr -cq 18 -b:v 0.",
}

# Software libx264 / libx265: CRF (lower = better) + x264/x265 preset names.
SOFTWARE_PRESETS: dict[str, dict[str, Any]] = {
    "speed": {"crf": 28, "preset": "veryfast"},
    "balanced": {"crf": 23, "preset": "medium"},
    "quality": {"crf": 18, "preset": "slow"},
}

SOFTWARE_BLURBS: dict[str, str] = {
    "speed": "Software encode (slower). Uses -preset veryfast -crf 28.",
    "balanced": "Software encode (slower). Uses -preset medium -crf 23.",
    "quality": "Software encode (slower). Uses -preset slow -crf 18.",
}

FAMILY_BLURBS = {
    "videotoolbox": VIDEOTOOLBOX_BLURBS,
    "nvenc": NVENC_BLURBS,
    "software": SOFTWARE_BLURBS,
}


def preset_blurb(family: str, preset: str) -> str:
    blurbs = FAMILY_BLURBS.get(family) or {}
    if preset in blurbs:
        return blurbs[preset]
    info = UI_PRESETS.get(preset) or {}
    return str(info.get("blurb") or "")


def ui_presets_for_family(family: str) -> dict[str, dict[str, Any]]:
    """Status payload presets: shared labels + family-specific blurbs."""
    out: dict[str, dict[str, Any]] = {}
    for key, base in UI_PRESETS.items():
        out[key] = {
            "label": base["label"],
            "blurb": preset_blurb(family, key),
        }
    return out

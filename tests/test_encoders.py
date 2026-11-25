from app.encoders.probe import (
    available_codec_choices,
    clear_encoder_cache,
    default_choice_id,
    get_encoder_names,
)
from app.encoders.quality import preset_blurb


def test_codec_list_macos_includes_videotoolbox_and_software():
    clear_encoder_cache()
    encoders = {
        "h264_videotoolbox",
        "hevc_videotoolbox",
        "libx264",
        "libx265",
        "h264_nvenc",  # should be ignored on macOS platform filter
    }
    choices = available_codec_choices(
        None,
        platform_name="macos",
        available_encoders=encoders,
    )
    ids = [c.id for c in choices]
    assert ids == [
        "h264_videotoolbox",
        "hevc_videotoolbox",
        "libx264",
        "libx265",
    ]
    soft = next(c for c in choices if c.id == "libx264")
    assert soft.hardware is False
    assert soft.disclaimer
    assert "software" in soft.label.lower()


def test_codec_list_windows_includes_nvenc_and_software():
    clear_encoder_cache()
    encoders = {"h264_nvenc", "hevc_nvenc", "libx264", "hevc_videotoolbox"}
    choices = available_codec_choices(
        None,
        platform_name="windows",
        available_encoders=encoders,
    )
    ids = [c.id for c in choices]
    assert "h264_nvenc" in ids
    assert "hevc_nvenc" in ids
    assert "libx264" in ids
    assert "hevc_videotoolbox" not in ids
    assert default_choice_id(choices) == "hevc_nvenc"


def test_codec_list_empty_when_nothing_available():
    choices = available_codec_choices(
        None,
        platform_name="windows",
        available_encoders=set(),
    )
    assert choices == []
    assert default_choice_id(choices) is None


def test_get_encoder_names_parses_ffmpeg_output(monkeypatch):
    clear_encoder_cache()

    class Result:
        stdout = (
            "Encoders:\n"
            " V..... h264_videotoolbox    VideoToolbox H.264\n"
            " V..... hevc_nvenc           NVIDIA NVENC HEVC\n"
            " V..... libx264              libx264 H.264\n"
            " V..... aac                  AAC\n"
        )
        stderr = ""

    monkeypatch.setattr(
        "app.encoders.probe.subprocess.run",
        lambda *args, **kwargs: Result(),
    )
    names = get_encoder_names("/fake/ffmpeg", force=True)
    assert names == {"h264_videotoolbox", "hevc_nvenc", "libx264"}


def test_preset_blurbs_are_family_specific():
    assert "realtime" in preset_blurb("videotoolbox", "speed")
    assert "cq" in preset_blurb("nvenc", "balanced").lower()
    assert "crf" in preset_blurb("software", "quality").lower()
    assert "realtime" not in preset_blurb("nvenc", "speed")

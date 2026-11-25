from app.encoders.nvenc import H264_ENCODER as NVENC_H264
from app.encoders.nvenc import HEVC_ENCODER as NVENC_HEVC
from app.encoders.software import H264_ENCODER as SOFT_H264
from app.encoders.software import HEVC_ENCODER as SOFT_HEVC
from app.encoders.videotoolbox import H264_ENCODER, HEVC_ENCODER
from app.ffmpeg import (
    PRESETS,
    build_ffmpeg_command,
    command_display,
    default_output_path,
    needs_scale_rounding_warning,
    output_path_for_input,
    parse_progress_fields,
    parse_progress_stream,
    resolve_output_path,
    scale_filter,
    scaled_output_size,
)

VT_ENCODERS = {"h264_videotoolbox", "hevc_videotoolbox", "libx264", "libx265"}
NVENC_ENCODERS = {"h264_nvenc", "hevc_nvenc", "libx264", "libx265"}


def test_h264_videotoolbox_flags():
    cmd = build_ffmpeg_command(
        input_path="/Users/me/clip.mov",
        output_path="/Users/me/clip_encoded.mp4",
        codec="h264_videotoolbox",
        profile="high",
        preset="balanced",
        ffmpeg_bin="/opt/homebrew/bin/ffmpeg",
        available_encoders=VT_ENCODERS,
        platform_name="macos",
    )
    assert cmd[0].endswith("ffmpeg")
    assert "-c:v" in cmd and cmd[cmd.index("-c:v") + 1] == H264_ENCODER
    assert "-c:a" in cmd and cmd[cmd.index("-c:a") + 1] == "copy"
    assert "-movflags" in cmd and cmd[cmd.index("-movflags") + 1] == "+faststart"
    assert "-q:v" in cmd and cmd[cmd.index("-q:v") + 1] == str(PRESETS["balanced"]["q"])
    assert "-realtime" in cmd and cmd[cmd.index("-realtime") + 1] == "0"
    assert "-prio_speed" in cmd and cmd[cmd.index("-prio_speed") + 1] == "0"
    assert "-progress" in cmd and cmd[cmd.index("-progress") + 1] == "pipe:1"
    assert "-nostdin" in cmd
    assert "-map" in cmd
    assert "libx264" not in cmd


def test_hevc_uses_videotoolbox_and_hvc1():
    cmd = build_ffmpeg_command(
        input_path="/tmp/in.mkv",
        output_path="/tmp/out.mp4",
        codec="hevc_videotoolbox",
        profile="main",
        preset="quality",
        ffmpeg_bin="ffmpeg",
        available_encoders=VT_ENCODERS,
        platform_name="macos",
    )
    assert cmd[cmd.index("-c:v") + 1] == HEVC_ENCODER
    assert "-tag:v" in cmd and cmd[cmd.index("-tag:v") + 1] == "hvc1"
    assert cmd[cmd.index("-q:v") + 1] == str(PRESETS["quality"]["q"])


def test_hevc_main10_sets_p010():
    cmd = build_ffmpeg_command(
        input_path="/tmp/in.mkv",
        output_path="/tmp/out.mp4",
        codec="hevc_videotoolbox",
        profile="main10",
        ffmpeg_bin="ffmpeg",
        available_encoders=VT_ENCODERS,
        platform_name="macos",
    )
    assert cmd[cmd.index("-pix_fmt") + 1] == "p010le"


def test_speed_preset_enables_realtime():
    cmd = build_ffmpeg_command(
        input_path="/tmp/in.mov",
        output_path="/tmp/out.mp4",
        codec="hevc_videotoolbox",
        preset="speed",
        ffmpeg_bin="ffmpeg",
        available_encoders=VT_ENCODERS,
        platform_name="macos",
    )
    assert cmd[cmd.index("-realtime") + 1] == "1"
    assert cmd[cmd.index("-prio_speed") + 1] == "1"


def test_legacy_codec_alias_resolves_to_videotoolbox():
    cmd = build_ffmpeg_command(
        input_path="/tmp/in.mov",
        output_path="/tmp/out.mp4",
        codec="h264",
        ffmpeg_bin="ffmpeg",
        available_encoders=VT_ENCODERS,
        platform_name="macos",
    )
    assert cmd[cmd.index("-c:v") + 1] == H264_ENCODER


def test_nvenc_h264_quality_mapping():
    cmd = build_ffmpeg_command(
        input_path=r"C:\Videos\in.mov",
        output_path=r"C:\Videos\out.mp4",
        codec="h264_nvenc",
        profile="high",
        preset="balanced",
        ffmpeg_bin="ffmpeg",
        available_encoders=NVENC_ENCODERS,
        platform_name="windows",
    )
    assert cmd[cmd.index("-c:v") + 1] == NVENC_H264
    assert cmd[cmd.index("-preset") + 1] == "p4"
    assert cmd[cmd.index("-rc") + 1] == "vbr"
    assert cmd[cmd.index("-cq") + 1] == "23"
    assert cmd[cmd.index("-b:v") + 1] == "0"
    assert "-realtime" not in cmd
    assert "-prio_speed" not in cmd
    assert cmd[cmd.index("-c:a") + 1] == "copy"


def test_nvenc_hevc_speed_and_hvc1():
    cmd = build_ffmpeg_command(
        input_path=r"C:\Videos\in.mov",
        output_path=r"C:\Videos\out.mp4",
        codec="hevc_nvenc",
        preset="speed",
        ffmpeg_bin="ffmpeg",
        available_encoders=NVENC_ENCODERS,
        platform_name="windows",
    )
    assert cmd[cmd.index("-c:v") + 1] == NVENC_HEVC
    assert cmd[cmd.index("-preset") + 1] == "p1"
    assert cmd[cmd.index("-cq") + 1] == "28"
    assert cmd[cmd.index("-tag:v") + 1] == "hvc1"
    assert "-realtime" not in cmd


def test_software_libx264_crf_mapping():
    cmd = build_ffmpeg_command(
        input_path="/tmp/in.mov",
        output_path="/tmp/out.mp4",
        codec="libx264",
        preset="quality",
        ffmpeg_bin="ffmpeg",
        available_encoders=VT_ENCODERS,
        platform_name="macos",
    )
    assert cmd[cmd.index("-c:v") + 1] == SOFT_H264
    assert cmd[cmd.index("-preset") + 1] == "slow"
    assert cmd[cmd.index("-crf") + 1] == "18"
    assert "-realtime" not in cmd
    assert "-prio_speed" not in cmd


def test_software_libx265_balanced():
    cmd = build_ffmpeg_command(
        input_path="/tmp/in.mov",
        output_path="/tmp/out.mp4",
        codec="libx265",
        preset="balanced",
        ffmpeg_bin="ffmpeg",
        available_encoders={"libx265"},
        platform_name="windows",
    )
    assert cmd[cmd.index("-c:v") + 1] == SOFT_HEVC
    assert cmd[cmd.index("-preset") + 1] == "medium"
    assert cmd[cmd.index("-crf") + 1] == "23"
    assert cmd[cmd.index("-tag:v") + 1] == "hvc1"


def test_original_resolution_has_no_scale():
    cmd = build_ffmpeg_command(
        input_path="/tmp/in.mov",
        output_path="/tmp/out.mp4",
        codec="hevc_videotoolbox",
        resolution_mode="original",
        ffmpeg_bin="ffmpeg",
        available_encoders=VT_ENCODERS,
        platform_name="macos",
    )
    assert "-vf" not in cmd


def test_scale_factor_filter():
    vf = scale_filter("factor", scale_factor=0.5)
    assert vf == "scale=iw*0.5:ih*0.5:force_divisible_by=2"
    cmd = build_ffmpeg_command(
        input_path="/tmp/in.mov",
        output_path="/tmp/out.mp4",
        codec="hevc_videotoolbox",
        resolution_mode="factor",
        scale_factor=0.5,
        ffmpeg_bin="ffmpeg",
        available_encoders=VT_ENCODERS,
        platform_name="macos",
    )
    assert cmd[cmd.index("-vf") + 1] == vf


def test_scale_pixels_both_axes_no_upscale():
    vf = scale_filter("pixels", max_width=1920, max_height=1080)
    assert "min(iw,1920)" in vf
    assert "min(ih,1080)" in vf
    assert "force_original_aspect_ratio=decrease" in vf
    assert "force_divisible_by=2" in vf


def test_scale_width_only():
    assert scale_filter("pixels", max_width=1280) == "scale='min(iw,1280)':-2"


def test_default_output_name():
    from pathlib import Path

    assert Path(default_output_path("/Users/me/Movies/holiday.mov")) == Path(
        "/Users/me/Movies/holiday_encoded.mp4"
    )
    assert Path(default_output_path("/Users/me/Movies/holiday.mov", "/Volumes/NAS/out")) == Path(
        "/Volumes/NAS/out/holiday_encoded.mp4"
    )


def test_output_name_refreshes_on_second_input_keeps_directory():
    from pathlib import Path

    first = output_path_for_input("/Users/me/Movies/clip_a.mov")
    assert Path(first) == Path("/Users/me/Movies/clip_a_encoded.mp4")
    second = output_path_for_input("/Users/me/Other/clip_b.mkv", first)
    assert Path(second) == Path("/Users/me/Movies/clip_b_encoded.mp4")
    custom_dir = output_path_for_input("/Users/me/clip_c.mov", "/Volumes/NAS/out/custom.mp4")
    assert Path(custom_dir) == Path("/Volumes/NAS/out/clip_c_encoded.mp4")


def test_scale_rounding_warning_1920x1080():
    half = scaled_output_size(1920, 1080, "pixels", max_width=960, max_height=540)
    assert half == (960, 540)
    assert needs_scale_rounding_warning(1920, 1080, "pixels", max_width=960, max_height=540) is False

    hd = scaled_output_size(1920, 1080, "pixels", max_width=1280, max_height=720)
    assert hd == (1280, 720)
    assert needs_scale_rounding_warning(1920, 1080, "pixels", max_width=1280, max_height=720) is False
    assert needs_scale_rounding_warning(1920, 1080, "pixels", max_width=1280) is False

    assert scaled_output_size(1920, 1080, "pixels", max_width=1000) == (1000, 562)
    assert needs_scale_rounding_warning(1920, 1080, "pixels", max_width=1000) is True
    assert needs_scale_rounding_warning(1920, 1080, "pixels", max_width=1000, max_height=1000) is True

    assert needs_scale_rounding_warning(1920, 1080, "factor", scale_factor=0.5) is False
    assert needs_scale_rounding_warning(1920, 1080, "factor", scale_factor=0.75) is False
    assert needs_scale_rounding_warning(1920, 1080, "original") is False
    assert needs_scale_rounding_warning(100, 100, "pixels", max_width=51, max_height=51) is True


def test_resolve_output_directory(tmp_path):
    out = resolve_output_path(str(tmp_path / "source.mov"), str(tmp_path))
    assert out == tmp_path / "source_encoded.mp4"


def test_command_display_quotes_spaces():
    text = command_display(["ffmpeg", "-i", "/Volumes/My Share/a.mov", "out.mp4"])
    assert "'/Volumes/My Share/a.mov'" in text


def test_parse_progress_percent_from_out_time_us():
    fields = {
        "frame": "120",
        "fps": "40.00",
        "out_time_us": "5000000",
        "out_time": "00:00:05.000000",
        "speed": "1.25x",
        "progress": "continue",
    }
    update = parse_progress_fields(fields, duration_seconds=10)
    assert update.percent == 50.0
    assert update.speed == "1.25x"
    assert update.out_time == "00:00:05.000000"


def test_parse_progress_end_is_100():
    fields = {"out_time_us": "999", "progress": "end"}
    update = parse_progress_fields(fields, duration_seconds=20)
    assert update.percent == 100.0


def test_parse_progress_negative_time():
    fields = {"out_time_us": "-1", "out_time": "-00:00:00.000001", "progress": "continue"}
    update = parse_progress_fields(fields, duration_seconds=10)
    assert update.out_time_us == 0
    assert update.percent == 0.0


def test_parse_progress_stream_blocks():
    chunk = (
        "frame=1\n"
        "out_time_us=1000\n"
        "progress=continue\n"
        "frame=2\n"
        "out_time_us=2000\n"
        "progress=end\n"
    )
    blocks = parse_progress_stream(chunk)
    assert len(blocks) == 2
    assert blocks[0]["progress"] == "continue"
    assert blocks[1]["progress"] == "end"

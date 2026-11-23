from app.ffmpeg import (
    HEVC_ENCODER,
    H264_ENCODER,
    PRESETS,
    build_ffmpeg_command,
    command_display,
    default_output_path,
    parse_progress_fields,
    parse_progress_stream,
    resolve_output_path,
    scale_filter,
)


def test_h264_videotoolbox_flags():
    cmd = build_ffmpeg_command(
        input_path="/Users/me/clip.mov",
        output_path="/Users/me/clip_encoded.mp4",
        codec="h264",
        profile="high",
        preset="balanced",
        ffmpeg_bin="/opt/homebrew/bin/ffmpeg",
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
        codec="hevc",
        profile="main",
        preset="quality",
        ffmpeg_bin="ffmpeg",
    )
    assert cmd[cmd.index("-c:v") + 1] == HEVC_ENCODER
    assert "-tag:v" in cmd and cmd[cmd.index("-tag:v") + 1] == "hvc1"
    assert cmd[cmd.index("-q:v") + 1] == str(PRESETS["quality"]["q"])


def test_hevc_main10_sets_p010():
    cmd = build_ffmpeg_command(
        input_path="/tmp/in.mkv",
        output_path="/tmp/out.mp4",
        codec="hevc",
        profile="main10",
        ffmpeg_bin="ffmpeg",
    )
    assert cmd[cmd.index("-pix_fmt") + 1] == "p010le"


def test_speed_preset_enables_realtime():
    cmd = build_ffmpeg_command(
        input_path="/tmp/in.mov",
        output_path="/tmp/out.mp4",
        preset="speed",
        ffmpeg_bin="ffmpeg",
    )
    assert cmd[cmd.index("-realtime") + 1] == "1"
    assert cmd[cmd.index("-prio_speed") + 1] == "1"


def test_original_resolution_has_no_scale():
    cmd = build_ffmpeg_command(
        input_path="/tmp/in.mov",
        output_path="/tmp/out.mp4",
        resolution_mode="original",
        ffmpeg_bin="ffmpeg",
    )
    assert "-vf" not in cmd


def test_scale_factor_filter():
    vf = scale_filter("factor", scale_factor=0.5)
    assert vf == "scale=iw*0.5:ih*0.5:force_divisible_by=2"
    cmd = build_ffmpeg_command(
        input_path="/tmp/in.mov",
        output_path="/tmp/out.mp4",
        resolution_mode="factor",
        scale_factor=0.5,
        ffmpeg_bin="ffmpeg",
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
    assert default_output_path("/Users/me/Movies/holiday.mov") == "/Users/me/Movies/holiday_encoded.mp4"
    assert (
        default_output_path("/Users/me/Movies/holiday.mov", "/Volumes/NAS/out")
        == "/Volumes/NAS/out/holiday_encoded.mp4"
    )


def test_resolve_output_directory():
    out = resolve_output_path("/tmp/source.mov", "/tmp")
    assert str(out).endswith("source_encoded.mp4")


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

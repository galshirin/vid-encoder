# Vid Encoder

Local web app for hardware-accelerated video encoding on Apple silicon. It runs FFmpeg with **VideoToolbox** (`h264_videotoolbox` / `hevc_videotoolbox`), copies audio, writes MP4 with faststart, and keeps a one-at-a-time job queue.

The UI is bound to **0.0.0.0:8080**, so this Mac and other devices on the same LAN can use it. There is no HTTPS and no port forwarding.

## Requirements

- macOS on Apple silicon (this project targets an M-series Mac)
- Python 3.9+ (Xcode Command Line Tools `python3` is enough)
- FFmpeg with VideoToolbox encoders (`h264_videotoolbox` / `hevc_videotoolbox`)
- Homebrew is only needed if FFmpeg is not already installed

### Python 3

If `python3 --version` is missing, install Command Line Tools:

```bash
xcode-select --install
python3 --version
```

If `python3` fails with an Xcode license error, point it at Command Line Tools first:

```bash
export DEVELOPER_DIR=/Library/Developer/CommandLineTools
```

`./run.sh` sets that automatically when CLT Python is present.

### Homebrew (if you need it for FFmpeg)

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

On Apple silicon, put Homebrew on your PATH (add to `~/.zprofile` if it is not already there):

```bash
echo 'eval "$(/opt/homebrew/bin/brew shellenv)"' >> ~/.zprofile
eval "$(/opt/homebrew/bin/brew shellenv)"
```

The app also looks for `ffmpeg` in `/opt/homebrew/bin` if it is not on `PATH`.

### FFmpeg

```bash
brew install ffmpeg
ffmpeg -hide_banner -encoders | grep videotoolbox
```

You should see `h264_videotoolbox` and `hevc_videotoolbox`.

## Run

From the project directory:

```bash
cd /Users/galshirin/Development/vid-encoder
./run.sh
```

`./run.sh` creates `.venv` if needed, installs `requirements.txt` (`fastapi`, `uvicorn`, `pydantic`, …), and starts `python -m app`.

Manual equivalent:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m app
```

Then open [http://127.0.0.1:8080](http://127.0.0.1:8080) on this Mac. The header also shows a LAN URL such as `http://10.x.x.x:8080` for other computers. Default bind is **0.0.0.0:8080**.

## Access from another computer

1. Start the app on the Mac that has FFmpeg / VideoToolbox.
2. On this Mac, copy the LAN URL from the UI (or `http://<this-Mac-LAN-IP>:8080`).
3. On the other device, open that URL in a browser. Use **Browse** or paste `/Users/...` / `/Volumes/...` paths. Do **not** use **Open… / Save…** remotely — those native dialogs appear on the host Mac only.
4. macOS may prompt to allow incoming connections for Python. Allow it (Firewall → allow `Python` / the app).

Optional shared token (off by default so localhost keeps working):

```bash
export VID_ENCODER_TOKEN='your-secret'
python -m app
```

Clients then send `X-Vid-Encoder-Token` or open `http://<lan-ip>:8080/?token=your-secret`. If the variable is unset, the LAN is open.

Bind/port overrides: `VID_ENCODER_HOST` (default `0.0.0.0`), `VID_ENCODER_PORT` (default `8080`).

## Encode behavior

| Setting | FFmpeg |
| --- | --- |
| Container | MP4 |
| H.264 | `-c:v h264_videotoolbox` |
| HEVC | `-c:v hevc_videotoolbox -tag:v hvc1` |
| Audio | `-c:a copy` (never re-encoded) |
| Faststart | `-movflags +faststart` |
| Progress | `-progress pipe:1` |

VideoToolbox has no x264-style preset. The UI maps **Speed / Balanced / Quality** onto the knobs FFmpeg actually exposes:

| Preset | Flags |
| --- | --- |
| Speed (default) | `-q:v 55 -realtime 1 -prio_speed 1` |
| Balanced | `-q:v 65 -realtime 0 -prio_speed 0` |
| Quality | `-q:v 80 -realtime 0 -prio_speed 0` |

Default codec is **HEVC**. Default preset is **Speed**.

`-q:v` is VideoToolbox constant quality on Apple silicon (0–100, higher is better). Bitrate and CRF controls are not shown.

Resolution:

- **Original** — no scale filter
- **Max pixels** — `scale=w='min(iw,W)':h='min(ih,H)':force_original_aspect_ratio=decrease:force_divisible_by=2` (no upscale)
- **Scale factor** — `scale=iw*F:ih*F:force_divisible_by=2`

Software `libx264` is never used as a fallback (`-allow_sw` is left off).

## Choosing files (local + SMB)

Browsers cannot give a local Python server a real filesystem path from `<input type="file">`. This app uses three methods that do work on macOS:

1. **Paste an absolute path** (`/Users/...` or `/Volumes/Share/...`)
2. **Browse** — in-app directory listing of Home, `/Users`, and `/Volumes`
3. **Open… / Save…** — native macOS dialogs via `osascript` (`choose file` / `choose file name`). These run on the **host Mac** only. Remote browsers should use Browse or paste a path.

SMB works when the share is already mounted in Finder. Mounted shares appear under `/Volumes`. Unmounted `smb://` URLs are not mounted for you, and this app does not store credentials.

Output folders are write-tested (a tiny temp file is created and deleted) before a job starts. Default output name is `{original}_encoded.mp4` in the source folder.

## History

Finished jobs (success, failed, cancelled) are stored in `~/.vid-encoder/history.json` and survive restarts. The live queue only keeps running and pending work. Override the data directory with `VID_ENCODER_DATA_DIR` if needed.

## Tests

```bash
source .venv/bin/activate
pytest
```

Tests cover command construction and progress parsing. They do not download sample video.

## Limitations

- The live queue lives in memory; restarting the server drops pending/running jobs. Conversion history is stored on disk.
- Audio is remuxed as-is. Codecs that MP4 cannot hold (for example FLAC or some PCM) will fail the job.
- HEVC playback in QuickTime/Safari needs the `hvc1` tag, which is always set.
- Native file dialogs only appear on the Mac running the server (`osascript`). Remote clients must Browse or paste paths.
- Binding to `0.0.0.0` exposes the UI on your LAN. Anyone on that network can queue encodes unless `VID_ENCODER_TOKEN` is set.

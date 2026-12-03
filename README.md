# Vid Encoder

Local web / desktop app for hardware-accelerated video encoding on **macOS**
(VideoToolbox) and **Windows** (NVIDIA NVENC). It runs FFmpeg, copies audio,
writes MP4 with faststart, and keeps a one-at-a-time job queue. Software
`libx264` / `libx265` are also offered when present (labeled as software / slower).

By default the UI binds **127.0.0.1:8080** (this machine only). Turn on **LAN
access** in the header and Save to listen on all interfaces; the port is
configurable. There is no HTTPS and no port forwarding.

License: **MIT** ([`LICENSE`](LICENSE)). Desktop builds also bundle **FFmpeg
(GPL)** and other open-source libraries — see
[`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).

## Features

- Hardware encode on macOS (VideoToolbox) and Windows (NVENC), plus software
  fallbacks when FFmpeg exposes them
- Browser UI (`python -m app`) or windowed desktop apps with bundled FFmpeg
- Multi-arch release zips via GitHub Actions:
  - macOS Apple Silicon + Intel
  - Windows x64 + ARM64
- Job history on disk; optional shared token for LAN use

**Not included yet:** Intel QSV, AMD AMF, Windows UNC/SMB path browsing, or
notarized / Authenticode-signed installers. Desktop zips are **unsigned**
(macOS ad-hoc; Windows unsigned).

## Requirements

- **macOS** (Apple silicon recommended) or **Windows** with an NVIDIA GPU for
  hardware encode (Windows ARM64 builds typically fall back to software)
- Python 3.9+
- FFmpeg with the encoders you want (desktop builds bundle their own):
  - macOS: `h264_videotoolbox` / `hevc_videotoolbox` (plus optional `libx264` / `libx265`)
  - Windows: `h264_nvenc` / `hevc_nvenc` (plus optional `libx264` / `libx265`)

### Python 3 (macOS)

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

### Python 3 (Windows)

Install [Python 3](https://www.python.org/downloads/) and ensure **Add python.exe
to PATH** is checked. Then `python --version` should work in PowerShell.

### FFmpeg (macOS)

Homebrew (if needed):

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
echo 'eval "$(/opt/homebrew/bin/brew shellenv)"' >> ~/.zprofile
eval "$(/opt/homebrew/bin/brew shellenv)"
brew install ffmpeg
ffmpeg -hide_banner -encoders | grep -E 'videotoolbox|libx264|libx265'
```

The app also looks for `ffmpeg` under `/opt/homebrew/bin` if it is not on `PATH`.

### FFmpeg (Windows)

Example with winget:

```powershell
winget install Gyan.FFmpeg
# Restart the terminal so PATH updates, then:
ffmpeg -hide_banner -encoders | findstr /i "nvenc libx264 libx265"
```

Ensure `ffmpeg.exe` and `ffprobe.exe` are on `PATH`. Full builds (e.g. Gyan)
usually include NVENC and libx264/libx265.

## Run (development)

### macOS / Linux shell

```bash
cd /path/to/vid-encoder
./run.sh
```

### Windows (PowerShell)

```powershell
cd path\to\vid-encoder
.\run.ps1
```

Both scripts create `.venv` if needed, install `requirements.txt`, and start
`python -m app`.

Manual equivalent:

```bash
python3 -m venv .venv          # Windows: python -m venv .venv
source .venv/bin/activate      # Windows: .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m app
```

Then open [http://127.0.0.1:8080](http://127.0.0.1:8080). LAN is **off** by
default; enable it in the header (then Save) to show a LAN URL for other
computers.

## macOS app (desktop)

Windowed `.app` (PyInstaller + pywebview) with a local uvicorn server and
**bundled FFmpeg**. Binaries are **not** stored in git — download them from
**GitHub Releases**, or build locally.

### Download (GitHub Releases)

1. Open the repo **Releases** page.
2. Download the zip that matches your Mac:
   - Apple Silicon → `Vid-Encoder-macos-arm64.zip`
   - Intel → `Vid-Encoder-macos-x86_64.zip`
3. Unzip, then **right-click → Open** the first time (unsigned / Gatekeeper).
   Double-click alone may be blocked.

### Build with GitHub Actions

Workflow: [`.github/workflows/macos-app.yml`](.github/workflows/macos-app.yml)
builds **both** arm64 (`macos-15`) and Intel (`macos-15-intel`) and attaches
both zips to the Release.

- **Preferred:** push a version tag so a Release is created and the zips are attached:

```bash
git tag v0.1.0
git push origin v0.1.0
```

- **Manual:** Actions → **macOS app** → **Run workflow** (uploads workflow
  artifacts; no Release unless you tagged).

Prefer tags / manual runs over building on every commit.

### Build locally

On the Mac architecture you want to ship (Apple Silicon or Intel):

```bash
./scripts/macos/build_app.sh
```

That creates `.venv-build`, installs `requirements.txt` +
`requirements-desktop.txt`, fetches arch-matched static ffmpeg/ffprobe into
`packaging/macos/vendor/ffmpeg/<arch>/` (gitignored), runs PyInstaller, copies
binaries into `Contents/Resources/bin/`, ad-hoc codesigns, and writes:

- `dist/Vid Encoder.app`
- `dist/Vid-Encoder-macos-arm64.zip` or `dist/Vid-Encoder-macos-x86_64.zip`

**Licenses:** MIT project license, third-party notices, and FFmpeg GPL texts land
under `Contents/Resources/licenses/`.

**LAN / port:** desktop defaults keep LAN **off**. Toggle LAN and the listen
port in the UI and Save — the desktop app rebinds in place (blocked while a job
is running). `python -m app` still needs a process restart for bind changes.

**Quit while encoding:** the desktop app confirms before close / quit
(including macOS ⌘Q) if a job is running; confirming stops the encode.

## Windows app (desktop)

Windowed onedir folder (PyInstaller + pywebview) with a local uvicorn server and
**bundled FFmpeg**. Binaries are **not** stored in git — download them from
**GitHub Releases**, or build locally.

**Prerequisites on the PC:**

- **WebView2** Evergreen Runtime (usually already present via Microsoft Edge).
  If the window fails to open, install the
  [WebView2 Runtime](https://developer.microsoft.com/microsoft-edge/webview2/).
- **NVIDIA drivers** for hardware NVENC on **x64**. **ARM64** Windows builds
  typically have no NVENC — the UI falls back to software `libx264` / `libx265`
  when present.

### Download (GitHub Releases)

1. Open the repo **Releases** page.
2. Download the zip that matches your PC:
   - 64-bit Intel/AMD → `Vid-Encoder-windows-x64.zip`
   - Windows on ARM → `Vid-Encoder-windows-arm64.zip`
3. **Unblock the zip before extracting** (required on many PCs): right-click the
   `.zip` → **Properties** → check **Unblock** → **OK**. Skipping this can make
   the app crash on launch with `Failed to resolve Python.Runtime.Loader.Initialize`
   (Windows blocks the bundled .NET DLL as “from the internet”).
4. Unzip, then run `Vid Encoder\Vid Encoder.exe`.
5. If you already extracted without unblocking, run
   `Vid Encoder\Unblock-App.ps1` once (or
   `Get-ChildItem -Recurse '...\Vid Encoder' | Unblock-File`), then start the app
   again.
6. First launch may show **Windows protected your PC** (unsigned). Choose
   **More info** → **Run anyway**.

### Build with GitHub Actions

Workflow: [`.github/workflows/windows-app.yml`](.github/workflows/windows-app.yml)
builds **both** x64 (`windows-latest`) and ARM64 (`windows-11-arm`) and attaches
both zips to the Release.

- **Preferred:** push a version tag (same tag can also receive the macOS zips):

```bash
git tag v0.1.0
git push origin v0.1.0
```

- **Manual:** Actions → **Windows app** → **Run workflow** (uploads workflow
  artifacts; no Release unless you tagged).

Prefer tags / manual runs over building on every commit.

### Build locally

On the Windows architecture you want to ship (x64 or ARM64):

```powershell
.\scripts\windows\build_app.ps1
```

That creates `.venv-build`, installs `requirements.txt` +
`requirements-desktop.txt`, fetches arch-matched static ffmpeg/ffprobe from
[BtbN/FFmpeg-Builds](https://github.com/BtbN/FFmpeg-Builds) **n8.1**
(NVENC-compatible with Maxwell/Pascal/Volta / drivers before 610) into
`packaging/windows/vendor/ffmpeg/<AMD64|ARM64>/` (gitignored), runs PyInstaller,
copies binaries into `_internal/bin/`, and writes:

- `dist\Vid Encoder\`
- `dist\Vid-Encoder-windows-x64.zip` or `dist\Vid-Encoder-windows-arm64.zip`

**Licenses:** MIT project license, third-party notices, and FFmpeg GPL texts land
under `_internal/licenses/`.

**LAN / port** and **quit while encoding** behave the same as the macOS desktop
app (in-process rebind; confirm before quit if a job is running).

Day-to-day development still uses `.\run.ps1` (browser mode, system FFmpeg on
`PATH`).

## Access from another computer

1. Start the app on the machine that has FFmpeg / the GPU encoder.
2. Enable **LAN access** in the header, set a port if needed, and Save (desktop
   rebinds automatically; wait if a job is running).
3. Copy the LAN URL from the UI (or `http://<lan-ip>:<port>`).
4. On the other device, open that URL. Use **Browse** or paste absolute paths.
   Do **not** use **Open… / Save…** remotely — those native dialogs appear on
   the host only.
5. The host OS may prompt to allow incoming connections.

Optional shared token (off by default so localhost keeps working):

```bash
export VID_ENCODER_TOKEN='your-secret'   # PowerShell: $env:VID_ENCODER_TOKEN='your-secret'
python -m app
```

Clients then send `X-Vid-Encoder-Token` or open
`http://<lan-ip>:8080/?token=your-secret`.

Bind/port overrides: `VID_ENCODER_HOST` / `VID_ENCODER_PORT` win over the saved
UI settings. Without overrides, defaults come from
`~/.vid-encoder/settings.json` (`lan: false`, `port: 8080` → host `127.0.0.1`).

## Encode behavior

| Setting | Behavior |
| --- | --- |
| Container | MP4 |
| macOS hardware | `-c:v h264_videotoolbox` / `hevc_videotoolbox` (`-tag:v hvc1` for HEVC) |
| Windows hardware | `-c:v h264_nvenc` / `hevc_nvenc` (`-tag:v hvc1` for HEVC) |
| Software | `-c:v libx264` / `libx265` when present (UI label includes “software”) |
| Audio | `-c:a copy` (never re-encoded) |
| Faststart | `-movflags +faststart` |
| Progress | `-progress pipe:1` |

The UI lists only encoders FFmpeg actually exposes. Quality presets
(**Speed / Balanced / Quality**) keep the same labels; each backend maps them
approximately:

| Preset | VideoToolbox | NVENC (approx.) | Software (approx.) |
| --- | --- | --- | --- |
| Speed | `-q:v 55 -realtime 1 -prio_speed 1` | `-preset p1 -rc vbr -cq 28` | `-preset veryfast -crf 28` |
| Balanced | `-q:v 65` | `-preset p4 -rc vbr -cq 23` | `-preset medium -crf 23` |
| Quality | `-q:v 80` | `-preset p7 -rc vbr -cq 18` | `-preset slow -crf 18` |

VideoToolbox-only flags (`-realtime` / `-prio_speed`) are **not** sent to NVENC
or software.

Default codec preference: hardware H.265 when available, then hardware H.264,
then software H.265 / H.264. Default preset is **Speed**.

Resolution:

- **Original** — no scale filter
- **Max pixels** — aspect-preserving scale, no upscale, even dimensions
- **Scale factor** — `scale=iw*F:ih*F:force_divisible_by=2`

## Choosing files

Browsers cannot give a local Python server a real filesystem path from
`<input type="file">`. This app uses:

1. **Paste an absolute path** (`/Users/...`, `/Volumes/...`, or `C:\Videos\...`)
2. **Browse** — in-app listing of allowed roots (Home + `/Volumes` on Mac; Home +
   fixed drives on Windows)
3. **Open… / Save…** — native dialogs on the host (`osascript` on macOS, tkinter
   on Windows)

Windows does **not** browse UNC paths (`\\server\share`). Mount a drive letter
or paste a local path.

Output folders are write-tested before a job starts. Default output name is
`{original}_encoded.mp4` in the source folder.

## History

Finished jobs (success, failed, cancelled) are stored in
`~/.vid-encoder/history.json` and survive restarts. The live queue only keeps
running and pending work. Override the data directory with
`VID_ENCODER_DATA_DIR` if needed.

## Tests

```bash
source .venv/bin/activate      # Windows: .\.venv\Scripts\Activate.ps1
pytest
```

Tests cover command construction per backend, codec probing (mocked), and path
rules. They do not require a real GPU or sample video.

## Limitations

- The live queue lives in memory; restarting the server drops pending/running
  jobs. Conversion history is stored on disk.
- Audio is remuxed as-is. Codecs that MP4 cannot hold (for example FLAC or some
  PCM) will fail the job.
- HEVC playback in QuickTime/Safari needs the `hvc1` tag, which is always set
  for HEVC outputs.
- Native file dialogs only appear on the machine running the server. Remote
  clients must Browse or paste paths.
- Binding to `0.0.0.0` exposes the UI on your LAN. Anyone on that network can
  queue encodes unless `VID_ENCODER_TOKEN` is set.
- No Intel QSV, AMD AMF, Windows UNC browsing, or signed / notarized installers
  yet.
- Windows release zips from the browser may need **Unblock** before extract (see
  Download steps). Otherwise pythonnet can fail loading `Python.Runtime.dll`.

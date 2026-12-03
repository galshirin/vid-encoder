# Third-party notices

Vid Encoder is MIT-licensed (see [`LICENSE`](LICENSE)). Desktop builds also
bundle other open-source components. Their licenses apply to those components.

## Bundled FFmpeg

Desktop apps ship `ffmpeg` / `ffprobe` binaries under the **GNU GPL v2 or later**,
as provided by the static-build sources used at fetch time.

License texts and the exact download URL / source tag for a given build are
copied into the app package:

- macOS: `Vid Encoder.app/Contents/Resources/licenses/ffmpeg/`
- Windows: `Vid Encoder\_internal\licenses\ffmpeg\`

Upstream: https://ffmpeg.org/ and https://github.com/FFmpeg/FFmpeg

On request, corresponding source for the bundled binaries will be provided as
required by the GPL.

## Python runtime dependencies (desktop / server)

These libraries are used by the application (and, for desktop builds, may be
included inside the PyInstaller bundle):

| Component | License | Notes |
| --- | --- | --- |
| FastAPI | MIT | Web API |
| Starlette | BSD-3-Clause | FastAPI dependency |
| Uvicorn | BSD-3-Clause | ASGI server |
| Pydantic / pydantic-core | MIT | Settings & models |
| AnyIO | MIT | Async helpers |
| python-multipart | Apache-2.0 | Form parsing |
| Click | BSD-3-Clause | CLI helpers (uvicorn) |
| h11 / httptools / websockets / wsproto | MIT / BSD | HTTP/WS stacks (uvicorn extras) |
| httpx / httpcore | BSD-3-Clause | HTTP client (tests & tooling) |
| idna | BSD-3-Clause | Internationalized domain names |
| certifi | MPL-2.0 | CA bundle |
| sniffio | Apache-2.0 / MIT | Async library detection |
| pywebview | BSD-3-Clause | Desktop window shell |
| PyInstaller | GPL-2.0-or-later with exception | Freeze tooling; bootloader under Apache-2.0; the exception allows distributing frozen apps under your own license |
| Python | PSF License | Embedded by PyInstaller |

Full license texts ship with each package on PyPI and in site-packages after
`pip install`. Desktop build scripts also place this file and the project
`LICENSE` under the app `licenses/` folder.

## System dependencies (not redistributed)

- **macOS VideoToolbox** — Apple system frameworks (not bundled).
- **NVIDIA NVENC** — requires NVIDIA drivers on the host (not bundled).
- **WebView2** (Windows) — Evergreen Runtime from Microsoft; usually already
  installed with Edge. Install separately if the desktop window fails to open.

# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for the Vid Encoder macOS .app (windowed).

FFmpeg is NOT embedded here — scripts/macos/build_app.sh copies vendor
binaries into Contents/Resources/bin after the build.
"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_all

# Analysis / EXE / PYZ / COLLECT / BUNDLE / SPECPATH are injected by PyInstaller.
spec_dir = Path(SPECPATH).resolve()
repo_root = spec_dir.parents[1]

datas = [
    (str(repo_root / "app" / "static"), "app/static"),
]
binaries = []
hiddenimports = [
    "uvicorn.logging",
    "uvicorn.loops",
    "uvicorn.loops.auto",
    "uvicorn.protocols",
    "uvicorn.protocols.http",
    "uvicorn.protocols.http.auto",
    "uvicorn.protocols.websockets",
    "uvicorn.protocols.websockets.auto",
    "uvicorn.lifespan",
    "uvicorn.lifespan.on",
    "uvicorn.lifespan.off",
]

# Pull in package data / dynamic imports used by the desktop stack.
for package in (
    "webview",
    "uvicorn",
    "fastapi",
    "starlette",
    "pydantic",
    "pydantic_core",
    "anyio",
    "httpx",
    "httpcore",
    "sniffio",
    "h11",
    "idna",
    "certifi",
    "click",
    "multipart",
    "python_multipart",
):
    try:
        pkg_datas, pkg_binaries, pkg_hidden = collect_all(package)
    except Exception:
        continue
    datas += pkg_datas
    binaries += pkg_binaries
    hiddenimports += pkg_hidden

a = Analysis(
    [str(repo_root / "app" / "desktop.py")],
    pathex=[str(repo_root)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Vid Encoder",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Vid Encoder",
)

app = BUNDLE(
    coll,
    name="Vid Encoder.app",
    icon=None,
    bundle_identifier="local.videncoder.app",
    info_plist={
        "CFBundleName": "Vid Encoder",
        "CFBundleDisplayName": "Vid Encoder",
        "CFBundleShortVersionString": "0.1.0",
        "CFBundleVersion": "0.1.0",
        "NSHighResolutionCapable": True,
        "NSAppTransportSecurity": {
            "NSAllowsLocalNetworking": True,
            "NSAllowsArbitraryLoads": True,
        },
    },
)

# Download static GPL ffmpeg + ffprobe for the current Windows architecture.
# Output: packaging/windows/vendor/ffmpeg/<AMD64|ARM64>/{ffmpeg.exe,ffprobe.exe,licenses/,NOTICE.txt,*.sha256}
$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$RawArch = [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString()
switch ($RawArch) {
    "X64" { $Arch = "AMD64" }
    "Arm64" { $Arch = "ARM64" }
    default {
        # Fall back to PROCESSOR_ARCHITECTURE / env used by older hosts.
        $envArch = $env:PROCESSOR_ARCHITECTURE
        if ($envArch -eq "AMD64" -or $envArch -eq "x86_64") {
            $Arch = "AMD64"
        }
        elseif ($envArch -eq "ARM64") {
            $Arch = "ARM64"
        }
        else {
            Write-Error "ERROR: unsupported architecture: $RawArch / $envArch"
        }
    }
}

$VendorDir = Join-Path $RepoRoot "packaging\windows\vendor\ffmpeg\$Arch"
$LicensesDir = Join-Path $VendorDir "licenses"
$TmpDir = Join-Path ([System.IO.Path]::GetTempPath()) ("vid-encoder-ffmpeg-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Force -Path $VendorDir, $LicensesDir, $TmpDir | Out-Null

# FFmpeg release tag used for LICENSE / COPYING texts (match preferred binary major).
# n8.1: latest BtbN line that still NVENC-encodes on Maxwell/Pascal/Volta (API 13.0 /
# drivers ~570–580). n9.x requires NVENC API 13.1 / driver >= 610.
$FfmpegSrcTag = "n8.1"
$ReleaseBase = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest"

function Get-Sha256([string]$Path) {
    return (Get-FileHash -Algorithm SHA256 -Path $Path).Hash.ToLowerInvariant()
}

function Verify-OrRecordSha {
    param(
        [string]$File,
        [string]$PinFile,
        [string]$Expected = ""
    )
    $actual = Get-Sha256 $File
    $baseName = Split-Path $File -Leaf

    if ($Expected) {
        $expectedNorm = $Expected.ToLowerInvariant()
        if ($actual -ne $expectedNorm) {
            Write-Error "ERROR: SHA256 mismatch for $baseName`n  expected: $expectedNorm`n  actual:   $actual"
        }
        Set-Content -Path $PinFile -Value "$actual  $baseName" -Encoding ascii
        Write-Host "    SHA256 OK ($actual)"
        return
    }

    if (Test-Path $PinFile) {
        $pinned = ((Get-Content -Path $PinFile -TotalCount 1) -split "\s+")[0].ToLowerInvariant()
        if ($pinned -and $actual -ne $pinned) {
            Write-Error "ERROR: SHA256 mismatch for $baseName vs $PinFile`n  pinned: $pinned`n  actual: $actual`nUpdate the pin file after verifying the new archive, or delete it to re-record."
        }
        Write-Host "    SHA256 OK ($actual)"
    }
    else {
        Set-Content -Path $PinFile -Value "$actual  $baseName" -Encoding ascii
        Write-Host "    Wrote new pin $PinFile ($actual)"
    }
}

function Download-File([string]$Url, [string]$Out) {
    Write-Host "==> Downloading $Url"
    try {
        Invoke-WebRequest -Uri $Url -OutFile $Out -UseBasicParsing
    }
    catch {
        Write-Error "ERROR: download failed: $Url`nUpdate the URL pins in scripts/windows/fetch_ffmpeg.ps1 (BtbN filenames change)."
    }
}

Write-Host "==> Host arch: $Arch"

switch ($Arch) {
    "AMD64" {
        $ZipName = "ffmpeg-n8.1-latest-win64-gpl-8.1.zip"
        $ZipSha = "9757878668926e7b7b3a60f7f6d31f60189faa31e97847a8319929a6f09aa068"
        $BtbnTarget = "win64"
    }
    "ARM64" {
        $ZipName = "ffmpeg-n8.1-latest-winarm64-gpl-8.1.zip"
        $ZipSha = "1015c9459cc456f2abee89a2136d2db146e8063345dccc8f226da0afb8ce7997"
        $BtbnTarget = "winarm64"
    }
}

$ZipUrl = "$ReleaseBase/$ZipName"
$ZipPath = Join-Path $TmpDir $ZipName
Download-File $ZipUrl $ZipPath
Verify-OrRecordSha -File $ZipPath -PinFile (Join-Path $VendorDir "ffmpeg-bundle.zip.sha256") -Expected $ZipSha

$ExtractRoot = Join-Path $TmpDir "extract"
New-Item -ItemType Directory -Force -Path $ExtractRoot | Out-Null
Expand-Archive -Path $ZipPath -DestinationPath $ExtractRoot -Force

$ffmpegSrc = Get-ChildItem -Path $ExtractRoot -Recurse -Filter "ffmpeg.exe" | Select-Object -First 1
$ffprobeSrc = Get-ChildItem -Path $ExtractRoot -Recurse -Filter "ffprobe.exe" | Select-Object -First 1
if (-not $ffmpegSrc -or -not $ffprobeSrc) {
    Get-ChildItem -Path $ExtractRoot -Recurse -File | Select-Object -First 40 | ForEach-Object { Write-Host $_.FullName }
    Write-Error "ERROR: could not find ffmpeg.exe / ffprobe.exe inside $ZipName"
}

Copy-Item -Force $ffmpegSrc.FullName (Join-Path $VendorDir "ffmpeg.exe")
Copy-Item -Force $ffprobeSrc.FullName (Join-Path $VendorDir "ffprobe.exe")

# Record extracted binary hashes for local audit (zip pin is authoritative for CI).
Verify-OrRecordSha -File (Join-Path $VendorDir "ffmpeg.exe") -PinFile (Join-Path $VendorDir "ffmpeg.exe.sha256")
Verify-OrRecordSha -File (Join-Path $VendorDir "ffprobe.exe") -PinFile (Join-Path $VendorDir "ffprobe.exe.sha256")

Write-Host "==> Fetching FFmpeg license texts (tag $FfmpegSrcTag)"
foreach ($name in @("LICENSE.md", "COPYING.LGPLv2.1", "COPYING.GPLv2")) {
    $url = "https://raw.githubusercontent.com/FFmpeg/FFmpeg/$FfmpegSrcTag/$name"
    Download-File $url (Join-Path $LicensesDir $name)
}

$FetchedOn = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
$Notice = @"
FFmpeg redistribution notice
============================

This directory contains static ffmpeg.exe and ffprobe.exe binaries redistributed
under the GNU General Public License (GPL), version 2 or later.

Architecture: $Arch
Download source: BtbN/FFmpeg-Builds ($BtbnTarget gpl static, n8.1)
Bundle URL: $ZipUrl
Fetched on: $FetchedOn

Corresponding FFmpeg source is available from:
  https://ffmpeg.org/
  https://github.com/FFmpeg/FFmpeg (tag / tree: $FfmpegSrcTag)
  https://github.com/BtbN/FFmpeg-Builds

License texts from that tag are in ./licenses/.
"@
Set-Content -Path (Join-Path $VendorDir "NOTICE.txt") -Value $Notice -Encoding utf8

Write-Host "==> Vendored ffmpeg ready at $VendorDir"
Get-Item (Join-Path $VendorDir "ffmpeg.exe"), (Join-Path $VendorDir "ffprobe.exe") |
    ForEach-Object { Write-Host ("    {0}  {1:N0} bytes" -f $_.Name, $_.Length) }

try {
    & (Join-Path $VendorDir "ffmpeg.exe") -hide_banner -version 2>&1 | Select-Object -First 2
}
catch {
    # Best-effort version print; do not fail the fetch.
}

Remove-Item -Recurse -Force $TmpDir -ErrorAction SilentlyContinue
Write-Host "==> Done"

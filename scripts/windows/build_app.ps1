# Build a windowed Windows onedir app with bundled (post-copy) FFmpeg, then zip it.
$ErrorActionPreference = "Stop"

$RepoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
Set-Location $RepoRoot

$RawArch = [System.Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString()
switch ($RawArch) {
    "X64" { $Arch = "AMD64"; $ArtifactArch = "x64" }
    "Arm64" { $Arch = "ARM64"; $ArtifactArch = "arm64" }
    default {
        $envArch = $env:PROCESSOR_ARCHITECTURE
        if ($envArch -eq "AMD64") {
            $Arch = "AMD64"
            $ArtifactArch = "x64"
        }
        elseif ($envArch -eq "ARM64") {
            $Arch = "ARM64"
            $ArtifactArch = "arm64"
        }
        else {
            Write-Error "ERROR: unsupported architecture: $RawArch / $envArch"
        }
    }
}

$Venv = Join-Path $RepoRoot ".venv-build"
$Spec = Join-Path $RepoRoot "packaging\windows\vid_encoder.spec"
$Vendor = Join-Path $RepoRoot "packaging\windows\vendor\ffmpeg\$Arch"
$AppDir = Join-Path $RepoRoot "dist\Vid Encoder"
$Internal = Join-Path $AppDir "_internal"
$BinDir = Join-Path $Internal "bin"
$LicenseDst = Join-Path $Internal "licenses\ffmpeg"
$ZipPath = Join-Path $RepoRoot "dist\Vid-Encoder-windows-$ArtifactArch.zip"

function Find-Python {
    if ($env:PYTHON -and (Get-Command $env:PYTHON -ErrorAction SilentlyContinue)) {
        return $env:PYTHON
    }
    $candidates = @(
        "$env:LOCALAPPDATA\Programs\Python\Python312\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python310\python.exe",
        "$env:LOCALAPPDATA\Programs\Python\Python39\python.exe"
    )
    foreach ($candidate in $candidates) {
        if (Test-Path $candidate) {
            return $candidate
        }
    }
    if (Get-Command py -ErrorAction SilentlyContinue) {
        return "py"
    }
    if (Get-Command python -ErrorAction SilentlyContinue) {
        return "python"
    }
    return $null
}

Write-Host "==> Building for $Arch ($ArtifactArch)"

$hostPython = Find-Python
if (-not $hostPython) {
    Write-Error "Python 3.9+ was not found. Install from https://www.python.org/downloads/ (enable Add to PATH) or set `$env:PYTHON."
}

Write-Host "==> Creating build venv at $Venv"
$VenvPython = Join-Path $Venv "Scripts\python.exe"
if (-not (Test-Path $VenvPython)) {
    if ($hostPython -eq "py") {
        & py -3 -m venv $Venv
    }
    else {
        & $hostPython -m venv $Venv
    }
}
$Python = $VenvPython
$Pip = Join-Path $Venv "Scripts\pip.exe"
& $Python -m pip install --upgrade pip
& $Pip install -r (Join-Path $RepoRoot "requirements.txt") -r (Join-Path $RepoRoot "requirements-desktop.txt")

Write-Host "==> Fetching vendored FFmpeg"
& (Join-Path $RepoRoot "scripts\windows\fetch_ffmpeg.ps1")

Write-Host "==> Cleaning previous dist/build outputs"
$pathsToRemove = @(
    (Join-Path $RepoRoot "build"),
    $AppDir,
    $ZipPath
)
foreach ($p in $pathsToRemove) {
    if (Test-Path $p) {
        Remove-Item -Recurse -Force $p
    }
}

Write-Host "==> Running PyInstaller"
$PyInstaller = Join-Path $Venv "Scripts\pyinstaller.exe"
& $PyInstaller --noconfirm --clean $Spec

if (-not (Test-Path (Join-Path $AppDir "Vid Encoder.exe"))) {
    Write-Error "ERROR: expected app folder missing: $AppDir"
}

Write-Host "==> Copying FFmpeg into _internal/bin"
New-Item -ItemType Directory -Force -Path $BinDir, $LicenseDst | Out-Null
Copy-Item -Force (Join-Path $Vendor "ffmpeg.exe") (Join-Path $BinDir "ffmpeg.exe")
Copy-Item -Force (Join-Path $Vendor "ffprobe.exe") (Join-Path $BinDir "ffprobe.exe")

Write-Host "==> Copying licenses"
Copy-Item -Force (Join-Path $Vendor "NOTICE.txt") (Join-Path $LicenseDst "NOTICE.txt")
$VendorLicenses = Join-Path $Vendor "licenses"
if (Test-Path $VendorLicenses) {
    Get-ChildItem -Path $VendorLicenses -File | ForEach-Object {
        Copy-Item -Force $_.FullName (Join-Path $LicenseDst $_.Name)
    }
}
$AppLicenses = Join-Path $Internal "licenses"
New-Item -ItemType Directory -Force -Path $AppLicenses | Out-Null
Copy-Item -Force (Join-Path $RepoRoot "packaging\windows\licenses\NOTICE.txt") (Join-Path $AppLicenses "NOTICE.txt")
Copy-Item -Force (Join-Path $RepoRoot "LICENSE") (Join-Path $AppLicenses "LICENSE")
Copy-Item -Force (Join-Path $RepoRoot "THIRD_PARTY_NOTICES.md") (Join-Path $AppLicenses "THIRD_PARTY_NOTICES.md")

Write-Host "==> Copying Unblock-App.ps1 helper"
Copy-Item -Force (Join-Path $RepoRoot "packaging\windows\Unblock-App.ps1") (Join-Path $AppDir "Unblock-App.ps1")

Write-Host "==> Creating zip"
if (Test-Path $ZipPath) {
    Remove-Item -Force $ZipPath
}
# Compress the onedir folder so unzip yields "Vid Encoder/Vid Encoder.exe".
Compress-Archive -Path $AppDir -DestinationPath $ZipPath -CompressionLevel Optimal

Write-Host ""
Write-Host "Built: $AppDir"
Write-Host "Zip:   $ZipPath"
Write-Host ""
Write-Host "SmartScreen note: this build is unsigned."
Write-Host "First open may show Windows protected your PC — More info → Run anyway."
Write-Host "Requires the Evergreen WebView2 Runtime (usually present via Microsoft Edge)."

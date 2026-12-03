# Clear Windows Mark-of-the-Web (Zone.Identifier) from this portable build.
# GitHub-downloaded zips tag extracted .NET DLLs as "from the internet"; that
# makes pythonnet fail with:
#   Failed to resolve Python.Runtime.Loader.Initialize from ...\Python.Runtime.dll
#
# Prefer unblocking the .zip in Explorer before extracting (Properties → Unblock).
# Use this script if you already extracted and the app crashes on launch.
$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
Write-Host "Unblocking files under: $Root"
Get-ChildItem -LiteralPath $Root -Recurse -File -ErrorAction SilentlyContinue |
    Unblock-File -ErrorAction SilentlyContinue
Write-Host "Done. Run 'Vid Encoder.exe' again."

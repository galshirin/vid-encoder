$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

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

$python = Find-Python
if (-not $python) {
  Write-Error "Python 3.9+ was not found. Install from https://www.python.org/downloads/ (enable Add to PATH) or set `$env:PYTHON."
}

$venvPython = Join-Path ".venv" "Scripts\python.exe"
if (-not (Test-Path $venvPython)) {
  if ($python -eq "py") {
    & py -3 -m venv .venv
  } else {
    & $python -m venv .venv
  }
}

if (-not (Test-Path $venvPython)) {
  Write-Error "Virtualenv python missing at $venvPython"
}

& $venvPython -m pip install -q -r requirements.txt
& $venvPython -m app

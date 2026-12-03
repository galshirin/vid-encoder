#!/usr/bin/env bash
# Build a windowed macOS .app with bundled (post-copy) FFmpeg, then zip it.
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "${REPO_ROOT}"

ARCH="$(uname -m)"
case "${ARCH}" in
  arm64|x86_64) ;;
  *)
    echo "ERROR: unsupported architecture: ${ARCH}" >&2
    exit 1
    ;;
esac

VENV="${REPO_ROOT}/.venv-build"
SPEC="${REPO_ROOT}/packaging/macos/vid_encoder.spec"
VENDOR="${REPO_ROOT}/packaging/macos/vendor/ffmpeg/${ARCH}"
APP_PATH="${REPO_ROOT}/dist/Vid Encoder.app"
RESOURCES="${APP_PATH}/Contents/Resources"
BIN_DIR="${RESOURCES}/bin"
LICENSE_DST="${RESOURCES}/licenses/ffmpeg"
ZIP_PATH="${REPO_ROOT}/dist/Vid-Encoder-macos-${ARCH}.zip"

echo "==> Building for ${ARCH}"

echo "==> Creating build venv at ${VENV}"
python3 -m venv "${VENV}"
# shellcheck disable=SC1091
source "${VENV}/bin/activate"
python -m pip install --upgrade pip
pip install -r "${REPO_ROOT}/requirements.txt" -r "${REPO_ROOT}/requirements-desktop.txt"

echo "==> Fetching vendored FFmpeg"
bash "${REPO_ROOT}/scripts/macos/fetch_ffmpeg.sh"

echo "==> Cleaning previous dist/build outputs"
rm -rf "${REPO_ROOT}/build" "${REPO_ROOT}/dist/Vid Encoder" "${APP_PATH}" "${ZIP_PATH}"

echo "==> Running PyInstaller"
pyinstaller --noconfirm --clean "${SPEC}"

if [[ ! -d "${APP_PATH}" ]]; then
  echo "ERROR: expected app bundle missing: ${APP_PATH}" >&2
  exit 1
fi

echo "==> Copying FFmpeg into Contents/Resources/bin"
mkdir -p "${BIN_DIR}" "${LICENSE_DST}"
cp -f "${VENDOR}/ffmpeg" "${BIN_DIR}/ffmpeg"
cp -f "${VENDOR}/ffprobe" "${BIN_DIR}/ffprobe"
chmod +x "${BIN_DIR}/ffmpeg" "${BIN_DIR}/ffprobe"
xattr -cr "${BIN_DIR}/ffmpeg" "${BIN_DIR}/ffprobe" 2>/dev/null || true

echo "==> Copying licenses"
cp -f "${VENDOR}/NOTICE.txt" "${LICENSE_DST}/NOTICE.txt"
cp -f "${VENDOR}/licenses/"* "${LICENSE_DST}/" 2>/dev/null || true
# Project + third-party notices at Resources/licenses/
mkdir -p "${RESOURCES}/licenses"
cp -f "${REPO_ROOT}/packaging/macos/licenses/NOTICE.txt" "${RESOURCES}/licenses/NOTICE.txt"
cp -f "${REPO_ROOT}/LICENSE" "${RESOURCES}/licenses/LICENSE"
cp -f "${REPO_ROOT}/THIRD_PARTY_NOTICES.md" "${RESOURCES}/licenses/THIRD_PARTY_NOTICES.md"

echo "==> Ad-hoc codesigning app bundle"
codesign --force --deep -s - "${APP_PATH}"

echo "==> Creating zip with ditto"
ditto -c -k --sequesterRsrc --keepParent "${APP_PATH}" "${ZIP_PATH}"

echo
echo "Built: ${APP_PATH}"
echo "Zip:   ${ZIP_PATH}"
echo
echo "Gatekeeper note: this build is unsigned / ad-hoc signed only."
echo "First open: right-click the app → Open (or open from the unzipped folder the same way)."
echo "Do not rely on double-click alone on a fresh Mac."

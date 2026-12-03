#!/usr/bin/env bash
# Download static GPL ffmpeg + ffprobe for the current macOS architecture.
# Output: packaging/macos/vendor/ffmpeg/{ffmpeg,ffprobe,licenses/,NOTICE.txt,*.sha256}
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
ARCH="$(uname -m)"
# Keep arm64 / x86_64 trees separate so local multi-arch builds do not clobber each other.
VENDOR_DIR="${REPO_ROOT}/packaging/macos/vendor/ffmpeg/${ARCH}"
LICENSES_DIR="${VENDOR_DIR}/licenses"
TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/vid-encoder-ffmpeg.XXXXXX")"
trap 'rm -rf "${TMP_DIR}"' EXIT

UA="Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
# FFmpeg release tag used for LICENSE / COPYING texts (match preferred binary major when possible).
FFMPEG_SRC_TAG="n9.1"

mkdir -p "${VENDOR_DIR}" "${LICENSES_DIR}"

download() {
  local url="$1"
  local out="$2"
  echo "==> Downloading ${url}"
  if ! curl -fL --retry 3 --retry-delay 2 -A "${UA}" -o "${out}" "${url}"; then
    echo "ERROR: download failed: ${url}" >&2
    echo "Update the URL pins in scripts/macos/fetch_ffmpeg.sh (osxexperts / evermeet filenames change)." >&2
    return 1
  fi
}

sha256_of() {
  shasum -a 256 "$1" | awk '{print $1}'
}

verify_or_record_sha() {
  local file="$1"
  local pin_file="$2"
  local expected="${3:-}"
  local actual
  actual="$(sha256_of "${file}")"

  if [[ -n "${expected}" ]]; then
    if [[ "${actual}" != "${expected}" ]]; then
      echo "ERROR: SHA256 mismatch for $(basename "${file}")" >&2
      echo "  expected: ${expected}" >&2
      echo "  actual:   ${actual}" >&2
      exit 1
    fi
    echo "${actual}  $(basename "${file}")" >"${pin_file}"
    echo "    SHA256 OK (${actual})"
    return
  fi

  if [[ -f "${pin_file}" ]]; then
    local pinned
    pinned="$(awk '{print $1; exit}' "${pin_file}")"
    if [[ -n "${pinned}" && "${actual}" != "${pinned}" ]]; then
      echo "ERROR: SHA256 mismatch for $(basename "${file}") vs ${pin_file}" >&2
      echo "  pinned: ${pinned}" >&2
      echo "  actual: ${actual}" >&2
      echo "Update the pin file after verifying the new binary, or delete it to re-record." >&2
      exit 1
    fi
    echo "    SHA256 OK (${actual})"
  else
    echo "${actual}  $(basename "${file}")" >"${pin_file}"
    echo "    Wrote new pin ${pin_file} (${actual})"
  fi
}

extract_binary() {
  local zip_path="$1"
  local dest_name="$2"
  local extract_root="${TMP_DIR}/extract-${dest_name}"
  rm -rf "${extract_root}"
  mkdir -p "${extract_root}"
  unzip -o -q "${zip_path}" -d "${extract_root}"

  local found
  found="$(find "${extract_root}" -type f -name "${dest_name}" | head -n 1 || true)"
  if [[ -z "${found}" ]]; then
    # evermeet / some zips may place a single nameless top-level binary
    found="$(find "${extract_root}" -type f -perm -111 | head -n 1 || true)"
  fi
  if [[ -z "${found}" ]]; then
    echo "ERROR: could not find ${dest_name} inside ${zip_path}" >&2
    find "${extract_root}" -maxdepth 3 -type f >&2 || true
    exit 1
  fi
  cp -f "${found}" "${VENDOR_DIR}/${dest_name}"
}

bless_binary() {
  local path="$1"
  chmod +x "${path}"
  xattr -cr "${path}" 2>/dev/null || true
  codesign -s - --force "${path}" >/dev/null
}

echo "==> Host arch: ${ARCH}"

FFMPEG_URL=""
FFPROBE_URL=""
FFMPEG_SHA=""
FFPROBE_SHA=""
SOURCE_LABEL=""

case "${ARCH}" in
  arm64)
    # Static GPL builds from osxexperts (Apple Silicon). Update filenames if the site bumps versions.
    # SHA256 values are for the extracted binaries (as published on osxexperts.net).
    FFMPEG_URL="https://www.osxexperts.net/ffmpeg91arm.zip"
    FFPROBE_URL="https://www.osxexperts.net/ffprobe91arm.zip"
    FFMPEG_SHA="f3cc9de031a39020b7285a62667b951949a0377483b7cbf708c7126234fda34f"
    FFPROBE_SHA="a663dbfafcd144f441834bc4af50077ccb969b635775612e5eddb6574f2caed0"
    SOURCE_LABEL="osxexperts.net (${ARCH})"
    ;;
  x86_64)
    # Static GPL Intel builds from osxexperts (evermeet is an alternative if these 404).
    FFMPEG_URL="https://www.osxexperts.net/ffmpeg80intel.zip"
    FFPROBE_URL="https://www.osxexperts.net/ffprobe80intel.zip"
    FFMPEG_SHA="df3f1e3facdc1ae0ad0bd898cdfb072fbc9641bf47b11f172844525a05db8d11"
    FFPROBE_SHA="5228e651e2bd67bb55819b27f6138351587b16d2b87446007bf35b7cf930d891"
    SOURCE_LABEL="osxexperts.net (${ARCH})"
    ;;
  *)
    echo "ERROR: unsupported architecture: ${ARCH}" >&2
    exit 1
    ;;
esac

download "${FFMPEG_URL}" "${TMP_DIR}/ffmpeg.zip"
download "${FFPROBE_URL}" "${TMP_DIR}/ffprobe.zip"

extract_binary "${TMP_DIR}/ffmpeg.zip" "ffmpeg"
extract_binary "${TMP_DIR}/ffprobe.zip" "ffprobe"

verify_or_record_sha "${VENDOR_DIR}/ffmpeg" "${VENDOR_DIR}/ffmpeg.sha256" "${FFMPEG_SHA}"
verify_or_record_sha "${VENDOR_DIR}/ffprobe" "${VENDOR_DIR}/ffprobe.sha256" "${FFPROBE_SHA}"

bless_binary "${VENDOR_DIR}/ffmpeg"
bless_binary "${VENDOR_DIR}/ffprobe"

echo "==> Verifying binary architecture (${ARCH})"
for bin in ffmpeg ffprobe; do
  info="$(file "${VENDOR_DIR}/${bin}")"
  echo "    ${info}"
  case "${ARCH}" in
    arm64)
      echo "${info}" | grep -qi 'arm64' || {
        echo "ERROR: ${bin} is not arm64" >&2
        exit 1
      }
      ;;
    x86_64)
      echo "${info}" | grep -qi 'x86_64' || {
        echo "ERROR: ${bin} is not x86_64" >&2
        exit 1
      }
      ;;
  esac
done

echo "==> Fetching FFmpeg license texts (tag ${FFMPEG_SRC_TAG})"
for name in LICENSE.md COPYING.LGPLv2.1 COPYING.GPLv2; do
  download \
    "https://raw.githubusercontent.com/FFmpeg/FFmpeg/${FFMPEG_SRC_TAG}/${name}" \
    "${LICENSES_DIR}/${name}"
done

cat >"${VENDOR_DIR}/NOTICE.txt" <<EOF
FFmpeg redistribution notice
============================

This directory contains static ffmpeg and ffprobe binaries redistributed under
the GNU General Public License (GPL), version 2 or later.

Architecture: ${ARCH}
Download source: ${SOURCE_LABEL}
ffmpeg URL: ${FFMPEG_URL}
ffprobe URL: ${FFPROBE_URL}
Fetched on: $(date -u +"%Y-%m-%dT%H:%M:%SZ")

Corresponding FFmpeg source is available from:
  https://ffmpeg.org/
  https://github.com/FFmpeg/FFmpeg (tag / tree: ${FFMPEG_SRC_TAG})

License texts from that tag are in ./licenses/.
EOF

echo "==> Vendored ffmpeg ready at ${VENDOR_DIR}"
ls -lh "${VENDOR_DIR}/ffmpeg" "${VENDOR_DIR}/ffprobe"
"${VENDOR_DIR}/ffmpeg" -hide_banner -version | head -n 2 || true

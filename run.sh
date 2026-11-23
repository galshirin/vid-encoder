#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"

if ! python3 -c "import sys" >/dev/null 2>&1; then
  if [ -x /Library/Developer/CommandLineTools/usr/bin/python3 ]; then
    export DEVELOPER_DIR=/Library/Developer/CommandLineTools
  fi
fi

PYTHON="${PYTHON:-python3}"
if [ ! -d .venv ]; then
  "$PYTHON" -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install -q -r requirements.txt
exec python -m app

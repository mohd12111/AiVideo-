#!/usr/bin/env bash
set -e
cd "$(dirname "${BASH_SOURCE[0]}")"
URL="http://127.0.0.1:8765"

# Auto-install required tools ONCE if FFmpeg, .venv, or core packages are missing
NEED_INSTALL=0
command -v ffmpeg >/dev/null 2>&1 || NEED_INSTALL=1
[[ ! -x ".venv/bin/python" ]] && NEED_INSTALL=1
if [[ -x ".venv/bin/python" ]]; then
  ".venv/bin/python" -c "import cv2, numpy, PIL, scipy" >/dev/null 2>&1 || NEED_INSTALL=1
fi
if [[ "$NEED_INSTALL" -eq 1 ]]; then
  echo "=== First-time setup: installing all required free tools ==="
  bash "./install/install.sh"
fi

echo "Opening Open Video Studio at $URL"
if command -v google-chrome >/dev/null 2>&1; then
  google-chrome --app="$URL" >/dev/null 2>&1 &
elif command -v chromium >/dev/null 2>&1; then
  chromium --app="$URL" >/dev/null 2>&1 &
elif command -v open >/dev/null 2>&1; then
  open "$URL" >/dev/null 2>&1 &
elif command -v xdg-open >/dev/null 2>&1; then
  xdg-open "$URL" >/dev/null 2>&1 &
fi

if [[ -x ".venv/bin/python" ]]; then
  exec ".venv/bin/python" ovs.py studio
else
  exec python3 ovs.py studio
fi

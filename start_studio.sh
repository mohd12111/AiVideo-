#!/usr/bin/env bash
set -e
cd "$(dirname "${BASH_SOURCE[0]}")"
URL="http://127.0.0.1:8765"

PY="python3"
[[ -x ".venv/bin/python" ]] && PY=".venv/bin/python"

# Auto-install ALL required tools & modules ONCE if any are missing
NEED_CORE=0
command -v ffmpeg >/dev/null 2>&1 || NEED_CORE=1
"$PY" -c "import cv2, numpy, PIL, scipy" >/dev/null 2>&1 || NEED_CORE=1
if [[ "$NEED_CORE" -eq 1 ]]; then
  echo "=== First-time setup: installing ALL required free tools & modules ==="
  bash "./install/install.sh" --with-transcribe --with-cutout --with-audio
  [[ -x ".venv/bin/python" ]] && PY=".venv/bin/python"
else
  "$PY" -c "import faster_whisper, rembg, librosa" >/dev/null 2>&1 || \
    "$PY" -m pip install -r requirements-transcribe.txt -r requirements-cutout.txt -r requirements-audio.txt
fi

# Auto-start server if not already listening & wait until /api/meta responds
if ! curl -fsS --max-time 1 "$URL/api/meta" >/dev/null 2>&1; then
  nohup "$PY" ovs.py studio >/tmp/ovs_studio.log 2>&1 &
  for _ in $(seq 1 30); do
    curl -fsS --max-time 1 "$URL/api/meta" >/dev/null 2>&1 && break
    sleep 0.5
  done
fi

if command -v google-chrome >/dev/null 2>&1; then
  google-chrome --app="$URL" >/dev/null 2>&1 &
elif command -v chromium >/dev/null 2>&1; then
  chromium --app="$URL" >/dev/null 2>&1 &
elif command -v open >/dev/null 2>&1; then
  open "$URL" >/dev/null 2>&1 &
elif command -v xdg-open >/dev/null 2>&1; then
  xdg-open "$URL" >/dev/null 2>&1 &
fi

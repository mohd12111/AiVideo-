#!/usr/bin/env bash
set -e
cd "$(dirname "${BASH_SOURCE[0]}")"
URL="http://127.0.0.1:8765"
STAMP="clients/.ovs_installed.ok"

PY="python3"
[[ -x ".venv/bin/python" ]] && PY=".venv/bin/python"

# Once installed (stamp exists), NEVER check or reinstall again - open instantly!
if [[ ! -f "$STAMP" ]]; then
  if ! command -v ffmpeg >/dev/null 2>&1 || ! "$PY" -c "import cv2, numpy, PIL, scipy" >/dev/null 2>&1; then
    bash "./install/install.sh" --with-transcribe --with-cutout --with-audio
    [[ -x ".venv/bin/python" ]] && PY=".venv/bin/python"
  fi
  mkdir -p clients
  echo "ok" > "$STAMP"
fi

# Start backend silently if not already listening & wait until /api/meta responds
if ! curl -fsS --max-time 1 "$URL/api/meta" >/dev/null 2>&1; then
  nohup "$PY" ovs.py studio --no-auto-install >/tmp/ovs_studio.log 2>&1 &
  for _ in $(seq 1 30); do
    curl -fsS --max-time 1 "$URL/api/meta" >/dev/null 2>&1 && break
    sleep 0.35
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

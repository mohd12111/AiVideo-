#!/usr/bin/env bash
cd "$(dirname "${BASH_SOURCE[0]}")"
URL="http://127.0.0.1:8765"
echo "Opening Open Video Studio v5.0.0 at $URL"
if command -v google-chrome >/dev/null 2>&1; then
  google-chrome --app="$URL" >/dev/null 2>&1 &
elif command -v chromium >/dev/null 2>&1; then
  chromium --app="$URL" >/dev/null 2>&1 &
elif command -v open >/dev/null 2>&1; then
  open "$URL" >/dev/null 2>&1 &
elif command -v xdg-open >/dev/null 2>&1; then
  xdg-open "$URL" >/dev/null 2>&1 &
fi
exec python3 ovs.py studio

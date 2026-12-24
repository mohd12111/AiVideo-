#!/usr/bin/env bash
cd "$(dirname "${BASH_SOURCE[0]}")"
PY="python3"
[[ -x ".venv/bin/python" ]] && PY=".venv/bin/python"
echo "Opening Open Video Studio at http://127.0.0.1:8765"
exec "$PY" studio/studio_app.py

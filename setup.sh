#!/usr/bin/env bash
# Open Video Studio v5.6.0 — One-Click Setup (macOS / Linux, 100% free & local)
# Usage: ./setup.sh [--core-only] [--check] [--no-launch]
set -euo pipefail

cd "$(dirname "$0")"
REPO_ROOT="$(pwd)"
MODE="full"
CHECK_ONLY=0
NO_LAUNCH=0
mkdir -p "$REPO_ROOT/clients"
LOG_FILE="$REPO_ROOT/clients/.ovs_setup.log"

for arg in "$@"; do
  case "$arg" in
    --core-only) MODE="core" ;;
    --check)     CHECK_ONLY=1 ;;
    --no-launch) NO_LAUNCH=1 ;;
  esac
done

echo "=== Open Video Studio v5.6.0 Setup ($(date)) mode=$MODE check=$CHECK_ONLY ===" > "$LOG_FILE"
echo ""
echo "========================================================================"
echo "  Open Video Studio v5.6.0 — One-Click Setup (100% Free & Local)"
echo "  Mode: $MODE | Log: clients/.ovs_setup.log"
echo "========================================================================"

PY="python3"
[[ -x "$REPO_ROOT/.venv/bin/python" ]] && PY="$REPO_ROOT/.venv/bin/python"

echo "[1/7] Checking hardware, disk space, internet and installed tools..."
if command -v "$PY" >/dev/null 2>&1; then
  "$PY" "$REPO_ROOT/install/setup_preflight.py" | tee -a "$LOG_FILE"
else
  echo "  [MISS] python3 not found yet."
fi

echo "[2/7] Checking / installing core system tools..."
if [[ "$CHECK_ONLY" -eq 1 ]]; then
  echo "  [CHECK] Would run install/install.sh for missing FFmpeg / Python / Node / HyperFrames."
else
  if ! command -v ffmpeg >/dev/null 2>&1 || ! command -v node >/dev/null 2>&1; then
    if [[ "$MODE" == "full" ]]; then
      bash "$REPO_ROOT/install/install.sh" --with-transcribe --with-cutout --with-audio >>"$LOG_FILE" 2>&1 || true
    else
      bash "$REPO_ROOT/install/install.sh" >>"$LOG_FILE" 2>&1 || true
    fi
    [[ -x "$REPO_ROOT/.venv/bin/python" ]] && PY="$REPO_ROOT/.venv/bin/python"
    echo "  [OK] Core tools step completed."
  else
    echo "  [SKIP] FFmpeg and Node.js already installed."
  fi
fi

echo "[3/7] Checking / installing Python modules ($MODE)..."
if [[ "$CHECK_ONLY" -eq 0 ]]; then
  "$PY" -c "import cv2, numpy, PIL, scipy" >/dev/null 2>&1 || \
    "$PY" -m pip install -r "$REPO_ROOT/requirements-core.txt" >>"$LOG_FILE" 2>&1
  if [[ "$MODE" == "full" ]]; then
    "$PY" -c "import faster_whisper, rembg, librosa, soundfile, pysubs2" >/dev/null 2>&1 || \
      "$PY" -m pip install -r "$REPO_ROOT/requirements-transcribe.txt" -r "$REPO_ROOT/requirements-cutout.txt" -r "$REPO_ROOT/requirements-audio.txt" >>"$LOG_FILE" 2>&1
  fi
  echo "  [OK] Python modules verified."
fi

echo "[4/7] Checking / downloading free CC0 models (YuNet + RNNoise)..."
if [[ "$CHECK_ONLY" -eq 0 ]]; then
  if [[ ! -f "$REPO_ROOT/assets/models/face_detection_yunet_2023mar.onnx" || ! -f "$REPO_ROOT/assets/models/sh.rnnn" ]]; then
    "$PY" "$REPO_ROOT/src/core/download_assets.py" --minimal >>"$LOG_FILE" 2>&1 || true
  fi
  echo "  [OK] CC0 models ready."
fi

echo "[5/7] Optional heavy tools (Blender, Inkscape, ImageMagick, Kdenlive)..."
if [[ "$CHECK_ONLY" -eq 0 && -t 0 ]]; then
  read -r -t 10 -p "  Install optional heavy graphics/NLE tools (~5 GB)? [y/N]: " ans || ans="N"
  if [[ "$ans" =~ ^[Yy]$ ]]; then
    bash "$REPO_ROOT/install/install.sh" --with-graphics --with-nle >>"$LOG_FILE" 2>&1 || true
    echo "  [OK] Optional heavy tools step completed."
  else
    echo "  [SKIP] Skipped optional heavy tools."
  fi
else
  echo "  [SKIP] Non-interactive / check-only mode."
fi

echo "[6/7] Running System Doctor..."
if [[ "$CHECK_ONLY" -eq 0 ]]; then
  "$PY" "$REPO_ROOT/ovs.py" doctor --no-write-profile >>"$LOG_FILE" 2>&1 || true
  echo "  [OK] Doctor check saved to clients/.ovs_setup.log."
fi

echo "[7/7] Summary:"
"$PY" "$REPO_ROOT/install/setup_preflight.py" || true
if [[ "$CHECK_ONLY" -eq 0 ]]; then
  echo "=== Setup complete! Open this folder in Antigravity or run: python ovs.py produce --help ==="
fi

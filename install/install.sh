#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
WITH_TRANSCRIBE=0
WITH_CUTOUT=0
WITH_AUDIO=0
WITH_GRAPHICS=0
WITH_NLE=0
WITH_STEMS=0
WITH_VAD=0
WITH_QUALITY_AI=0
SKIP_DOWNLOADS=0

for arg in "$@"; do
  case "$arg" in
    --minimal) ;; # Default is already lightweight core
    --with-transcribe) WITH_TRANSCRIBE=1 ;;
    --with-cutout) WITH_CUTOUT=1 ;;
    --with-audio) WITH_AUDIO=1 ;;
    --with-graphics) WITH_GRAPHICS=1 ;;
    --with-nle) WITH_NLE=1 ;;
    --with-stems) WITH_STEMS=1 ;;
    --with-vad) WITH_VAD=1 ;;
    --with-quality-ai) WITH_QUALITY_AI=1 ;;
    --skip-downloads) SKIP_DOWNLOADS=1 ;;
    --with-all)
      WITH_TRANSCRIBE=1; WITH_CUTOUT=1; WITH_AUDIO=1; WITH_GRAPHICS=1; WITH_NLE=1 ;;
    *) echo "Unknown flag: $arg" && exit 1 ;;
  esac
done

echo "=== Open Video Studio v3.3.0 — macOS / Linux Installer ==="

if [[ "$(uname -s)" == "Darwin" ]]; then
  if ! command -v brew >/dev/null 2>&1; then
    echo "Install Homebrew first: https://brew.sh" && exit 1
  fi
  brew install ffmpeg python@3.12 node || true
  if [[ "$WITH_GRAPHICS" -eq 1 ]]; then
    brew install --cask blender inkscape || true
    brew install imagemagick yt-dlp || true
  fi
  if [[ "$WITH_NLE" -eq 1 ]]; then
    brew install --cask kdenlive audacity || true
  fi
elif command -v apt-get >/dev/null 2>&1; then
  sudo apt-get update -y
  sudo apt-get install -y ffmpeg python3 python3-venv python3-pip nodejs npm
  if [[ "$WITH_GRAPHICS" -eq 1 ]]; then
    sudo apt-get install -y blender imagemagick inkscape yt-dlp || true
  fi
  if [[ "$WITH_NLE" -eq 1 ]]; then
    sudo apt-get install -y kdenlive audacity || true
  fi
fi

if ! command -v hyperframes >/dev/null 2>&1; then
  npm install -g hyperframes || true
fi

python3 -m venv "$REPO_ROOT/.venv"
"$REPO_ROOT/.venv/bin/pip" install --upgrade pip
"$REPO_ROOT/.venv/bin/pip" install -r "$REPO_ROOT/requirements-core.txt"
[[ "$WITH_TRANSCRIBE" -eq 1 ]] && "$REPO_ROOT/.venv/bin/pip" install -r "$REPO_ROOT/requirements-transcribe.txt"
[[ "$WITH_CUTOUT" -eq 1 ]]     && "$REPO_ROOT/.venv/bin/pip" install -r "$REPO_ROOT/requirements-cutout.txt"
[[ "$WITH_AUDIO" -eq 1 ]]      && "$REPO_ROOT/.venv/bin/pip" install -r "$REPO_ROOT/requirements-audio.txt"
[[ "$WITH_STEMS" -eq 1 ]]      && "$REPO_ROOT/.venv/bin/pip" install "demucs>=4.0.1"
[[ "$WITH_VAD" -eq 1 ]]        && "$REPO_ROOT/.venv/bin/pip" install "silero-vad>=5.1"

mkdir -p "$REPO_ROOT"/clients \
         "$REPO_ROOT"/assets/{models,hdri,audio/music,audio/sfx}
"$REPO_ROOT/.venv/bin/python" "$REPO_ROOT/src/agency/brand_kit.py" init template_client --name "Template Client" --preset general_clean

if [[ "$SKIP_DOWNLOADS" -eq 0 ]]; then
  DL_FLAG="--minimal"
  [[ "$WITH_GRAPHICS" -eq 1 ]] && DL_FLAG=""
  "$REPO_ROOT/.venv/bin/python" "$REPO_ROOT/src/core/download_assets.py" $DL_FLAG
fi
if [[ "$WITH_QUALITY_AI" -eq 1 ]]; then
  bash "$REPO_ROOT/install/install_ai_quality.sh"
fi
"$REPO_ROOT/.venv/bin/python" "$REPO_ROOT/src/core/doctor.py"
echo "Done! Optional extras: --with-transcribe --with-cutout --with-audio --with-graphics --with-nle --with-all"

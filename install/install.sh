#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MINIMAL=0
WITH_NLE=0
WITH_STEMS=0
WITH_VAD=0
WITH_QUALITY_AI=0

for arg in "$@"; do
  case "$arg" in
    --minimal) MINIMAL=1 ;;
    --with-nle) WITH_NLE=1 ;;
    --with-stems) WITH_STEMS=1 ;;
    --with-vad) WITH_VAD=1 ;;
    --with-quality-ai) WITH_QUALITY_AI=1 ;;
    *) echo "Unknown flag: $arg" && exit 1 ;;
  esac
done

echo "=== Open Video Studio — macOS / Linux Installer ==="

if [[ "$(uname -s)" == "Darwin" ]]; then
  if ! command -v brew >/dev/null 2>&1; then
    echo "Install Homebrew first: https://brew.sh" && exit 1
  fi
  brew install ffmpeg python@3.12 node || true
  if [[ "$MINIMAL" -eq 0 ]]; then
    brew install --cask blender inkscape || true
    brew install imagemagick yt-dlp || true
  fi
  if [[ "$WITH_NLE" -eq 1 ]]; then
    brew install --cask kdenlive audacity || true
  fi
elif command -v apt-get >/dev/null 2>&1; then
  sudo apt-get update -y
  sudo apt-get install -y ffmpeg python3 python3-venv python3-pip nodejs npm
  if [[ "$MINIMAL" -eq 0 ]]; then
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
"$REPO_ROOT/.venv/bin/pip" install -r "$REPO_ROOT/requirements.txt"
[[ "$WITH_STEMS" -eq 1 ]] && "$REPO_ROOT/.venv/bin/pip" install "demucs>=4.0.1"
[[ "$WITH_VAD" -eq 1 ]] && "$REPO_ROOT/.venv/bin/pip" install "silero-vad>=5.1"

mkdir -p "$REPO_ROOT"/01_raw_uploads/video_01 \
         "$REPO_ROOT"/02_merged_rough_cuts \
         "$REPO_ROOT"/03_analysis_and_scripts \
         "$REPO_ROOT"/04_assets_and_elements/{audio/music,audio/sfx,broll,hdri,models,models_3d} \
         "$REPO_ROOT"/05_project_scenes "$REPO_ROOT"/06_previews "$REPO_ROOT"/07_final_exports

DL_FLAG=""
[[ "$MINIMAL" -eq 1 ]] && DL_FLAG="--minimal"
"$REPO_ROOT/.venv/bin/python" "$REPO_ROOT/src/core/download_assets.py" $DL_FLAG
if [[ "$WITH_QUALITY_AI" -eq 1 ]]; then
  bash "$REPO_ROOT/install/install_ai_quality.sh"
fi
"$REPO_ROOT/.venv/bin/python" "$REPO_ROOT/src/core/doctor.py"
echo "Done! Launch Web Studio via ./start_studio.sh"

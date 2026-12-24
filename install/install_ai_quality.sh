#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
TOOLS_DIR="$REPO_ROOT/04_assets_and_elements/tools_ai"
mkdir -p "$TOOLS_DIR"

echo "=== Open Video Studio — Device-Aware AI Quality Setup (macOS/Linux) ==="
OS="$(uname -s)"
HAS_NVIDIA=0
command -v nvidia-smi >/dev/null 2>&1 && HAS_NVIDIA=1
echo "OS: $OS | NVIDIA CUDA: $HAS_NVIDIA"

echo "Probing FFmpeg hardware encoders..."
for enc in h264_nvenc hevc_nvenc av1_nvenc h264_qsv h264_videotoolbox hevc_videotoolbox h264_vaapi; do
  if ffmpeg -y -hide_banner -loglevel error -f lavfi -i "testsrc=size=320x180:rate=30:duration=0.2" -c:v "$enc" -f null - >/dev/null 2>&1; then
    echo "  [OK] $enc"
  fi
done

if [[ "$OS" == "Linux" ]] && [[ "$HAS_NVIDIA" -eq 1 || -e /usr/lib/x86_64-linux-gnu/libvulkan.so.1 ]]; then
  echo "[INFO] Vulkan/CUDA detected — you can install Real-ESRGAN & RIFE ncnn-vulkan into $TOOLS_DIR"
  echo "  Real-ESRGAN: https://github.com/xinntao/Real-ESRGAN/releases"
  echo "  RIFE:        https://github.com/nihui/rife-ncnn-vulkan/releases"
elif [[ "$OS" == "Darwin" ]]; then
  echo "[INFO] macOS detected — FFmpeg uses Apple VideoToolbox (h264_videotoolbox/hevc_videotoolbox) + zscale + minterpolate automatically."
  echo "  Optional AI upscaler for Apple Silicon: https://github.com/xinntao/Real-ESRGAN/releases (macos zip)"
else
  echo "[INFO] CPU-safe mode enabled: FFmpeg zscale (spline36) + deband + cas + minterpolate + libx265 10-bit."
fi

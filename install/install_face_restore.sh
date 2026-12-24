#!/usr/bin/env bash
set -euo pipefail
echo "=== Open Video Studio — AI Actor / Face Restoration Check ==="
if command -v nvidia-smi >/dev/null 2>&1; then
  echo "[OK] NVIDIA CUDA GPU detected — compatible with Real-ESRGAN, CodeFormer (fidelity=0.75) & GFPGAN."
  echo "  Real-ESRGAN: https://github.com/xinntao/Real-ESRGAN"
  echo "  CodeFormer:  https://github.com/sczhou/CodeFormer"
else
  echo "[CPU-SAFE MODE] Use built-in YuNet face-masked enhancer right now:"
  echo "  python ovs.py actor-restore --input raw.mp4 --out restored.mp4 --target-res 1080p --compare face_check.png"
fi

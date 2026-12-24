# Installation Guide

## Requirements
- **OS:** Windows 10/11 (with `winget`), macOS (with Homebrew), or Ubuntu/Debian Linux (`apt`).
- **Disk:** ~1.5 GB for `-Minimal`, ~4–6 GB for default (with Blender/Inkscape/ImageMagick), ~8 GB with `-WithNle`.
- **Internet:** Required once during setup to install packages and download CC0 models/HDRIs. Afterward, editing runs **100% offline**.

## Modes
- **Default:** `.\install\install.ps1` / `install.bat` / `./install/install.sh`
- **Minimal:** `.\install\install.ps1 -Minimal` / `./install/install.sh --minimal`
- **Full Editor Desk:** `.\install\install.ps1 -WithNle` / `./install/install.sh --with-nle`
- **Check Only (Windows):** `.\install\install.ps1 -CheckOnly`

## Verifying Your Install
```bash
python ovs.py doctor
```
`doctor.py` writes `profile.local.json` with recommended Whisper model, FFmpeg encoder, and Blender sample counts matched to your hardware.

## Re-running Model Downloads
```bash
python ovs.py download
```
Downloads:
- `04_assets_and_elements/models/sh.rnnn` (RNNoise BSD-3-Clause)
- `04_assets_and_elements/models/face_detection_yunet_2023mar.onnx` (YuNet MIT)
- `04_assets_and_elements/hdri/studio_small_09_2k.hdr` (Poly Haven CC0)
- `04_assets_and_elements/hdri/photo_studio_loft_hall_2k.hdr` (Poly Haven CC0)

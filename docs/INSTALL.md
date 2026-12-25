# Installation Guide (v5.6.0)

## One-Click Setup (Easiest)
- **Windows:** Double-click **`Setup_Open_Video_Studio.bat`** (right in the repo root).
- **macOS / Linux:** Run `./setup.sh`.
- **Flags:** `--core-only` (lightweight install), `--check` (dry-run audit, zero changes), `--no-launch` (skip auto-start).
- Full install log is saved to `clients/.ovs_setup.log`.
- Pre-flight checker (`install/setup_preflight.py`) probes CPU, RAM, GPU, free disk, internet, CLI tools, Python modules, and CC0 models before installing anything.

## Requirements
- **OS:** Windows 10/11 (`winget`), macOS (Homebrew), or Ubuntu/Debian Linux (`apt`).
- **Disk:** ~1.0–1.5 GB for lightweight default, ~5–6 GB with `-WithGraphics` (Blender, Inkscape, ImageMagick, 2K HDRIs), ~8 GB with `-WithAll`.
- **Internet:** Needed once during setup; editing runs **100% offline** afterward.

## Modular Install Modes
Default install is fast and lightweight (`FFmpeg`, `Python`, `Node`, `HyperFrames`, `requirements-core.txt`, plus lightweight `sh.rnnn` & `face_detection_yunet_2023mar.onnx`).

- **Light Default:** `.\install\install.ps1` / `install.bat` / `./install/install.sh`
- **Add Whisper Captions:** `-WithTranscribe` / `--with-transcribe` *(or `pip install -r requirements-transcribe.txt`)*
- **Add Product Cutouts:** `-WithCutout` / `--with-cutout` *(or `pip install -r requirements-cutout.txt`)*
- **Add Beat-Sync Audio:** `-WithAudio` / `--with-audio` *(or `pip install -r requirements-audio.txt`)*
- **Add Heavy Graphics (Blender, Inkscape, ImageMagick, `yt-dlp`, 2K HDRIs):** `-WithGraphics` / `--with-graphics`
- **Add NLE Desk (Kdenlive, Audacity):** `-WithNle` / `--with-nle`
- **Full Studio Workstation:** `-WithAll` / `--with-all`
- **Skip Model Downloads:** `-SkipDownloads` / `--skip-downloads`
- **Check Only (Windows):** `.\install\install.ps1 -CheckOnly`

## Verifying Your Install
```bash
python ovs.py doctor
```
`doctor.py` probes your GPU/encoders and writes `profile.local.json`.

## Re-running Model & HDRI Downloads
```bash
python ovs.py download            # Full CC0 models + 2K studio HDRIs
python ovs.py download --minimal  # Lightweight RNNoise + YuNet only
```
Downloads into `assets/`:
- `assets/models/sh.rnnn` (RNNoise BSD-3-Clause)
- `assets/models/face_detection_yunet_2023mar.onnx` (YuNet MIT)
- `assets/hdri/studio_small_09_2k.hdr` (Poly Haven CC0, full mode)
- `assets/hdri/photo_studio_loft_hall_2k.hdr` (Poly Haven CC0, full mode)

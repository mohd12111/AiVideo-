# Installation Guide (v3.3.0)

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

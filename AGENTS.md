# Agent Guide — Open Video Studio

Instructions for AI coding agents (**Antigravity**, **Cursor**, **Claude Code**, **VS Code Copilot**) working inside this repository.

## Core Principles
1. **100% local & zero-token:** Never introduce paid cloud APIs or telemetry keys. Use FFmpeg, Blender, HyperFrames, `faster-whisper`, OpenCV YuNet, `librosa`, `rembg`, ImageMagick, and Inkscape.
2. **Universal (product-agnostic):** Keep all scripts, presets, and templates usable for **any product or business** — never hardcode private client names, logos, or drive paths (`f:\...`, `C:\Users\...`).
3. **Use the unified CLI:** Run commands through `python ovs.py <command>`:
   - `python ovs.py doctor` — inspect installed tools, GPU profile, FFmpeg filters & CC0 assets
   - `python ovs.py edit <folder> --preset <id> --aspect 9:16|16:9|1:1` — full resumable pipeline
   - `python ovs.py test` — compile check + synthetic smoke test (no internet required)
   - `python ovs.py hygiene` — privacy, binary, secret & path-leak scanner (must pass before commits)
4. **Never commit private media:** Raw uploads (`01_raw_uploads/`), renders (`06_previews/`, `07_final_exports/`), downloaded audio/B-roll, `.onnx`/`.rnnn`/`.hdr` binaries, and `.env` files are strictly gitignored.

## Repository Map
- `ovs.py` — single cross-platform CLI entrypoint
- `src/core/` — `doctor.py`, `download_assets.py`, `auto_edit.py`
- `src/media/` — `video_pipeline.py`, `local_polish.py`, `local_cutout.py`, `export_otio.py`
- `src/audio/` — `local_transcribe.py`, `beat_sync.py`, `sfx_mixer.py`
- `src/graphics/` — `captions_builder.py`, `face_safe_zones.py`, `blender_product_3d.py`
- `src/studio/` — local drag-and-drop Web UI (`studio_app.py`, `studio_ui.html`)
- `presets/` — 6 universal industry presets
- `assets/luts/` — 5 math-generated cinema `.cube` LUTs
- `assets/templates/` — reusable HyperFrames HTML compositions
- `install/` — `install.ps1`, `install.sh`, `install.bat` (root `install.bat` delegates here)

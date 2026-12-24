# Open Video Studio

**One command installs every free, local video-editing tool you need** and turns raw clips (`1.mp4 → 2.mp4 → 3.mp4`) into polished, color-graded, beat-synced, captioned videos — for **any product or business**, with **zero paid APIs and zero AI tokens**.

Works identically in **PowerShell, Windows CMD, VS Code, Antigravity, Cursor, Git Bash, macOS, and Linux** — or double-click with no terminal at all.

## One-Command Install

| Platform | Command |
| --- | --- |
| **Windows (PowerShell)** | `.\install\install.ps1` *(or `install.bat`)* |
| **Windows (CMD / Double-click)** | `install.bat` |
| **macOS / Linux / Git Bash** | `chmod +x install/install.sh start_studio.sh && ./install/install.sh` |

Optional flags: `-Minimal` / `--minimal` (fast core), `-WithNle` / `--with-nle` (+ Kdenlive & Audacity), `-WithStems` / `--with-stems` (+ `demucs`), `-WithVad` / `--with-vad` (+ `silero-vad`), `-CheckOnly` (Windows audit only).

## One Clean CLI Everywhere (`python ovs.py`)
```bash
python ovs.py doctor                                              # Check tools, GPU & FFmpeg filters
python ovs.py download                                            # Fetch CC0 models & 2K HDRIs
python ovs.py edit video_01 --preset industrial_mechanical        # Full resumable editing pipeline
python ovs.py studio                                              # Launch local drag-and-drop Web UI
python ovs.py test                                                # Compile check + synthetic smoke test
python ovs.py hygiene                                             # Privacy, binary & path-leak scan
```

## Project Layout
```text
open-video-studio/
├── ovs.py                     # Single cross-platform CLI entrypoint
├── install.bat                # Windows CMD / double-click installer wrapper
├── Start_Video_Studio.bat     # Double-click Web Studio launcher (Windows)
├── start_studio.sh            # Web Studio launcher (macOS / Linux)
├── AGENTS.md                  # Ready-made guide for Antigravity, Cursor & Claude Code
├── .vscode/                   # One-click tasks & recommended extensions
├── install/                   # install.ps1, install.sh, install.bat
├── src/
│   ├── core/                  # doctor.py, download_assets.py, auto_edit.py
│   ├── media/                 # video_pipeline.py, local_polish.py, local_cutout.py, export_otio.py
│   ├── audio/                 # local_transcribe.py, beat_sync.py, sfx_mixer.py
│   ├── graphics/              # captions_builder.py, face_safe_zones.py, blender_product_3d.py
│   └── studio/                # studio_app.py, studio_ui.html
├── presets/                   # 6 universal industry presets
├── assets/
│   ├── luts/                  # 5 original cinema 3D .cube LUTs
│   └── templates/             # Reusable HyperFrames HTML compositions
├── workspace_template/        # Blank 01_raw_uploads scaffold copied on setup
├── docs/                      # INSTALL, PRESETS, HARDWARE_GUIDE, TROUBLESHOOTING
└── tests/                     # check_repo_hygiene.py, smoke_test.py
```

## Documentation
- [Installation Guide](docs/INSTALL.md) · [Presets & LUTs](docs/PRESETS.md) · [Hardware Guide](docs/HARDWARE_GUIDE.md) · [Troubleshooting](docs/TROUBLESHOOTING.md) · [Agent Guide](AGENTS.md)

## License
MIT — see [LICENSE](LICENSE).

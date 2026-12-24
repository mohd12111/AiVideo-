# Open Video Studio

**One command installs every free, local video-editing tool you need** and turns raw clips (`1.mp4 → 2.mp4 → 3.mp4`) into polished, color-graded, beat-synced, captioned videos — for **any product or business**, with **zero paid APIs and zero AI tokens**.

## Features
- **One-command setup** (`install.ps1` for Windows, `install.sh` for macOS/Linux) with idempotent checks, isolated `.venv`, auto-downloaded CC0 models/HDRIs, and `doctor.py`.
- **Works for any industry:** 6 universal presets (`general_clean`, `industrial_mechanical`, `ecommerce_product`, `food_beverage`, `real_estate_local`, `software_saas`).
- **Real film-editing toolchain:** FFmpeg, Blender HDRI 3D, HyperFrames kinetic motion & captions, `faster-whisper`, OpenCV 5 YuNet face-safe zones, `librosa` beat sync, `rembg` cutouts, ImageMagick, Inkscape, `yt-dlp`, plus optional Kdenlive & Audacity.
- **5-look cinema 3D `.cube` LUT pack:** `neutral_film_balance`, `warm_commercial`, `cool_industrial`, `high_contrast_doc`, `golden_product`.
- **Local drag-and-drop Web UI** (`Start_Video_Studio.bat` / `./start_studio.sh`) — zero CLI needed for non-technical editors.
- **Strict privacy by default:** `.gitignore` and `tests/check_repo_hygiene.py` block raw uploads, exports, audio, client logos, HDRIs, and secrets from ever being committed.

## One-Command Install

### Windows (PowerShell)
```powershell
git clone https://github.com/<your-username>/open-video-studio.git
cd open-video-studio
.\install.ps1
```

### macOS / Linux
```bash
git clone https://github.com/<your-username>/open-video-studio.git
cd open-video-studio
chmod +x install.sh start_studio.sh
./install.sh
```

### Optional Install Flags
| Flag (Windows / Unix) | Adds |
| --- | --- |
| `-Minimal` / `--minimal` | Fast core install (skips Blender, ImageMagick, Inkscape, HDRIs) |
| `-WithNle` / `--with-nle` | Installs **Kdenlive** + **Audacity** for manual NLE & audio mastering |
| `-WithStems` / `--with-stems` | Adds **demucs** (vocal/music separation for noisy footage) |
| `-WithVad` / `--with-vad` | Adds **silero-vad** (neural voice-activity detection) |
| `-CheckOnly` | Audits existing tools without changing anything (Windows) |

## Quickstart
1. Drop numbered clips into `01_raw_uploads\video_01\` (`1.mp4`, `2.mp4`, `3.mp4`).
2. **Visual option:** Double-click `Start_Video_Studio.bat` (or run `./start_studio.sh`) → opens `http://127.0.0.1:8765`.
3. **CLI option (one command, resumable):**
   ```bash
   python scripts/auto_edit.py video_01 --preset industrial_mechanical --aspect 9:16
   ```
   Useful flags: `--dry-run`, `--from-step captions`, `--music path/to/track.mp3`, `--keywords "word1,word2"`.
4. Preview your render in `06_previews\`, or export `.edl` directly into **Kdenlive / DaVinci Resolve / Premiere** via `python scripts/export_otio.py video_01`.

## Documentation
- [Installation Guide](docs/INSTALL.md)
- [Presets & LUT Guide](docs/PRESETS.md)
- [Hardware Guide (CPU vs. GPU)](docs/HARDWARE_GUIDE.md)
- [Troubleshooting](docs/TROUBLESHOOTING.md)

## License
MIT — see [LICENSE](LICENSE). External open-source tools and CC0 assets remain under their respective licenses and are not redistributed inside this repository.

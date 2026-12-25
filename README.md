# Open Video Studio v5.6.0

**Clarity-First 4K Video Editor, Paid-Client Agency Suite & Universal Business Ads Studio** — 100% local, zero paid APIs, zero AI tokens.

Works identically in **PowerShell, Windows CMD, VS Code, Antigravity, Cursor, Git Bash, macOS, and Linux** — or double-click **`Start_Video_Studio.bat`** (frameless desktop app window) or **`index.html`** directly to browse **all 51 required modules**!

## One-Click Setup (Recommended)
| Platform | Command / File |
| --- | --- |
| **Windows (Full Studio)** | Double-click **`Setup_Open_Video_Studio.bat`** *(flags: `--core-only`, `--check`, `--no-launch`)* |
| **macOS / Linux (Full Studio)** | `chmod +x setup.sh start_studio.sh install/install.sh && ./setup.sh` |

The 7-step setup checks your CPU/RAM/GPU/disk, installs only missing free tools & Python modules (FFmpeg, Python, Node, HyperFrames, Whisper, Rembg, Librosa), downloads free CC0 models (YuNet + RNNoise), offers optional heavy graphics/NLE tools, creates the **Open Video Studio** Desktop icon, logs to `clients/.ovs_setup.log`, and launches the app!

## Manual / Modular Install
The default `install.bat` / `install.ps1` / `install.sh` install is lightweight & fast (`requirements-core.txt` only):

| Platform | Command |
| --- | --- |
| **Windows (Light Default)** | `.\install.bat` *(or `.\install\install.ps1`)* |
| **macOS / Linux (Light Default)** | `chmod +x install/install.sh start_studio.sh && ./install/install.sh` |

**Optional feature flags:** `-WithTranscribe` (`--with-transcribe`), `-WithCutout` (`--with-cutout`), `-WithAudio` (`--with-audio`), `-WithGraphics` (`--with-graphics`: Blender/ImageMagick/Inkscape/`yt-dlp`/2K HDRIs), `-WithNle` (`--with-nle`: Kdenlive/Audacity), `-WithQualityAI` (`--with-quality-ai`), `-WithAll` (`--with-all`), `-SkipDownloads` (`--skip-downloads`), `-CheckOnly` (Windows audit).

## Canonical Workspace Layout (`clients/`)
Every CLI tool and the Web Studio share **`src/core/paths.py`** — zero legacy root `01..07` clutter:
```text
clients/<client>/
  01_raw_uploads/<project>/        # Drop raw videos, photos & brief/ad_brief here
  assets/logos/                    # Client logos & brand B-roll
  02_auto_workspace/               # Auto-created merged cuts, analysis, scenes & previews
  03_final_deliveries/<project>/   # Final 4K masters, covers & Delivery ZIP
```

## What's Inside (51 Unified Commands via `python ovs.py`)

### 1. Clarity-First 4K Film & Post-Production
- **Find & Stop Softness:** `trace-quality` compares raw → merged → final (resolution, bitrate, FPS, Laplacian sharpness + zoomed Before/After PNG), `audit-source` catches weak clips before editing, `local_polish.py` adds gentle adjustable CAS clarity (`--clarity 0.14`, `--preview-sec 3 --compare`), and `qa` prints sharpness retention % + `BEFORE_AFTER_CLARITY.png` in `QA_REPORT.md`.
- **Native / 4K Default Protection:** Never silently downscales previews to `720p`, preserves source FPS, defaults film grain to `0`, and refuses to silently upscale low-res clips (`--allow-upscale` opt-in).
- **Zoom-Safe Actor Restoration (`actor-restore`):** OpenCV YuNet face-masked luma sharpening + chroma de-block + CRF 10 mezzanine + optional CUDA/Vulkan AI check (`install_face_restore.{ps1,sh}`).
- **Autonomous Film Crew (`v4.0.0` — `story-edit`, `direct`, `camera-op`, `cine-score`, `audio-repair`, `trim-silence`, `learn`):** Auto-detects boring/duplicate clips & builds 10-style timelines (`.edl`), prompt-to-style Director (*"Netflix documentary"*), smooth YuNet face/Shorts tracking, `0–100` cinematography score + overlay PNG, auto-detecting Audio Repair Studio (fan, AC, `50/60 Hz` hum, mild echo, wind, traffic, clicks, loudness), silence/`"um"` trimmer, auto-exposure rescue (`--fix-exposure`), private client style memory & safe read-only update check.
- **Built-In Video/Script Brain (`understand`, `script-plan`):** 100% free local classifier (10 Video Types + 10 Content Types), script beat parser (`hook/problem/demo/proof/offer/cta`), filler/WPM/CTA alerts, and B-roll matching → editable `edit_plan.json`.
- **Creative Toolkit (`captions`, `transition`, `element`, `animate`, `parallax`, `preview-styles`):** 8 modern 4K caption/subtitle styles (HTML + styled `.ass`), 18 audio-preserving 4K/60p transitions (+ optional `-22 dB` SFX), 12 reusable 4K elements, 8 camera motion FX, 4K parallax curves, and a client-branded `STYLE_GALLERY.png`.
- **Smart Voice & Music Auto-Balance (`cinema-mix`):** Measures real voice & music LUFS before mixing, holds your `-18 dB` speech-to-music gap with `+6 dB` outro swell, 4 voice presets (`phone_rescue`, `broadcast_warm`, `natural`, `loud_clear`), and saves `audio_balance.json`.
- **Color, Sound & Motion:** `color-match`, `film-look` (8 original `.cube` LUTs), `scopes`, `speed-ramp`, `export-master` (HW-probed 720p–8K, ProRes 422 HQ, HEVC/AV1 10-bit), `vmaf`.

### 2. Strict Zero-Fabricated-Claims Ads Engine
```bash
python ovs.py ad-analyze my_campaign --client acme_cafe --cutouts
python ovs.py ad-make my_campaign --client acme_cafe --preview-copy
python ovs.py ad-make my_campaign --client acme_cafe --blueprint product_showcase_offer --formats 9:16-4k,1:1-4k,16:9-4k
```
- Refuses to invent headlines, benefits, offers, proof, or CTAs when `ad_brief.json` is incomplete (`--allow-placeholders` marks drafts explicitly).

### 3. Paid-Client Agency Suite & Safe Web Studio (`v3.3.0`)
- Multi-client brand kits (`client`), fast `720p` edit proxies (`proxy`), watermarked drafts (`draft-review`), timecoded revisions (`revisions`), safe-zone proofs (`safezone`), thumbnails (`thumbnail`), license manifest (`license-manifest`), one-command Delivery ZIP (`deliver`).
- **Web Studio (`python ovs.py studio`):** Canonical `clients/` picker, 4K master defaults, clarity control, Ad Copy Preview button, streaming **2 GB** uploads (extension allowlist + path-traversal safety), and active-job lock (`HTTP 409`).

### Quick Commands
```bash
python ovs.py doctor                                                # Tools, GPU & assets check
python ovs.py trace-quality --raw raw.mp4 --final out.mp4 --compare q.png
python ovs.py edit promo_01 --client acme_cafe --clarity 0.14       # Full resumable 4K pipeline
python ovs.py studio                                                # Local Web Studio UI
python ovs.py hygiene                                               # Git-backed privacy & leak scan
python ovs.py test                                                  # Automated smoke test
```

## Documentation
- [Studio App Guide](docs/STUDIO_APP_GUIDE.md) · [Director Guide](docs/DIRECTOR_GUIDE.md) · [Creative Toolkit](docs/CREATIVE_TOOLKIT.md) · [Folder Guide](docs/FOLDER_GUIDE.md) · [Installation Guide](docs/INSTALL.md) · [Quality 4K & Clarity Guide](docs/QUALITY_GUIDE.md) · [Agency Workflow](docs/AGENCY_WORKFLOW.md) · [Agent Guide](AGENTS.md)

## License
MIT — see [LICENSE](LICENSE). External open-source tools and CC0 assets remain under their own licenses.

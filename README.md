# Open Video Studio v8.0.0 — Agent-First 4K Video Engine

**Zero browser UI. Zero web server. Zero paid APIs required.** Built to run directly inside **Antigravity**, **Claude Code**, **Cursor**, **VS Code**, or any **Terminal** (Windows, macOS & Linux) with real local `FFmpeg`, `OpenCV YuNet`, `rembg (ONNX)`, `RNNoise`, `faster-whisper`, `librosa`, `HyperFrames`, and `Blender 5.3`.

> [!IMPORTANT]
> **AI Connection Is Important for Best Quality:**
> The local FFmpeg / OpenCV / RNNoise engines handle rendering, audio repair, color, and captions offline — **but connecting an AI is strongly recommended** for smart script-to-scene planning, B-roll relevance matching, visual frame critique, style learning, and self-healing QA:
> 1. **Best Option — Run Directly Inside an AI Coding Agent:** Open this repo in **Antigravity** *(recommended)*, Claude Code, Cursor, or VS Code Copilot. The agent reads your `*_QA_SHEET.jpg` frames directly, spots visual issues, writes bespoke `HyperFrames` / `Blender` / `FFmpeg` edits, and iterates across `v1 → v2 → v3`.
> 2. **Headless CLI AI Models (Free Cloud APIs or Local Ollama):** When running `python ovs.py produce` outside an AI agent, configure at least one free model key inside gitignored **`clients/.ovs_ai_config.json`** (never committed!):
>    - **Google Gemini Free Tier** (`https://aistudio.google.com/apikey`) — best script planner **+ Vision QA**
>    - **NVIDIA NIM Free** (`https://build.nvidia.com/`) — strong Nemotron / reasoning fallback
>    - **Groq / OpenRouter Free** (`:free` models) or **Ollama Local** (offline)
>    - Without any AI connected, `produce` still works via local transcript/keyword fallbacks — but editing decisions, B-roll matching, and self-critique quality will be noticeably simpler.

> *(The retired browser UI from earlier releases is permanently preserved in Git history at tag **`v7.5.0-last-ui`**.)*

## Quick Start (One Command)
```powershell
python ovs.py produce `
  --video "clients/<client>/01_raw_uploads/<ep>/raw.mp4" `
  --prompt "Viral Hormozi Reel, punchy hook, clean factory B-roll, clear voice" `
  --mode preview
```
Every run automatically:
- Allocates a **non-destructive version** (`v1 → v2 → v3`, never overwrites!)
- Loads `clients/<client>/brand.json` & `learned_style.json`
- Runs **Dynamic Auto Multi-Mix** (multiple caption styles, spatial placements, camera motions & optical transitions tailored per scene!)
- Repairs voice with **`RNNoise (sh.rnnn)`**, detects BPM via **`librosa`**, mixes ducked music + SFX, and normalizes loudness
- Pulls script-matched commercial-safe B-roll from **Coverr**, **Unsplash**, **Openverse**, **Wikimedia Commons**, and **NASA**
- Enforces **sharpness, exposure & LUFS QA gates** (7-Agent Self-Healing Crew, max 2 passes)
- Exports a labeled **6-frame `*_QA_SHEET.jpg`** + **`CINE_SCORE_OVERLAY.png`** so Antigravity inspects the **real rendered frames** directly

## Creative Catalog (`python ovs.py presets`)
- **15 Caption Styles (+ Auto):** `hormozi_pop`, `beast_bold`, `reel_bounce`, `karaoke_highlight`, `stacked_punch`, `bold_creator`, `glass_pill`, `editorial_frameless`, `two_tone_editorial`, `outline_ghost`, `neon_glow`, `cinema_subtitle`, `typewriter_doc`, `minimal_mono`, `split_accent`
- **12 Spatial Placements (+ Auto):** `behind_actor` *(3D `rembg` ONNX)*, `curved_arc`, `curved_under`, `above_head` *(YuNet)*, `chin_track` *(YuNet)*, `side_callout`, `left_stack`, `right_stack`, `diagonal_tilt`, `hook_to_bottom`, `top_banner`, `safe_bottom`
- **7 Camera Styles:** `auto`, `snap_hook_zoom`, `punch_zoom`, `ken_burns_push`, `handheld_doc`, `orbit_drift`, `calm_tripod`
- **18 Optical Transitions:** `auto`, `whip_left/right/up/down`, `zoom_in`, `dissolve`, `luma_fade`, `film_burn`, `slide_left/right`, `circle_open`, `radial_wipe`, `diag_wipe`, `squeeze_h`, `pixelize`, `hl_wind`, `hard_cut`

## Setup — Just Tell Your AI *"Install it"* (No Installer Scripts!)
Open this folder in **Antigravity**, **VS Code (Copilot)**, **Claude Code**, or **Cursor** and say:
> **"Install it"**

Your AI agent reads [AGENTS.md](AGENTS.md), checks `python ovs.py toolchain`, creates `.venv`, installs `requirements-core.txt` (plus optional `transcribe`/`cutout`/`audio`), installs missing CLI tools (`ffmpeg`, etc.), downloads free CC0 models (`python ovs.py download`), and verifies with `python ovs.py doctor` — **zero `.bat` / `.ps1` / `.sh` installer files.**

Manual one-liner (optional):
```powershell
python -m venv .venv; .\.venv\Scripts\pip install -r requirements-core.txt; python ovs.py download; python ovs.py doctor
```

## Useful Commands (`python ovs.py --help`)
```powershell
python ovs.py toolchain                          # Check all 20 installed local tools & models
python ovs.py presets                            # Print full JSON creative style catalog
python ovs.py style-learn <client_slug>          # Extract LUT, captions, camera, tx, LUFS & BPM
python ovs.py audit-source clip.mp4              # Check resolution, FPS & bitrate before edit
python ovs.py cine-score --video clip.mp4 --out-dir qa
python ovs.py thumbnail --video final.mp4 --title "HEADLINE" --client c --project ep --out-dir thumbs
python ovs.py hygiene                            # Git-backed privacy & leak scanner
```

See [AGENTS.md](AGENTS.md) and [.agents/skills/open-video-studio/SKILL.md](.agents/skills/open-video-studio/SKILL.md) for the full Antigravity editing playbook.

# Open Video Studio v8.5.0 — Plan-First, Agent-First 4K Video Engine

**Zero browser UI. Zero web server. Zero paid APIs required.** Built to run directly inside **Antigravity**, **Claude Code**, **Cursor**, **VS Code**, or any **Terminal** (Windows, macOS & Linux) with real local `FFmpeg`, `OpenCV YuNet`, `rembg (ONNX)`, `RNNoise`, `faster-whisper`, `librosa`, `HyperFrames`, and `Blender 5.3`.

> [!IMPORTANT]
> **AI Connection Is Recommended for Best Quality:**
> The local FFmpeg / OpenCV / RNNoise engines handle planning, storyboarding, grading, audio polish, and captions offline — **and connecting an AI coding agent** (Antigravity, Claude Code, Cursor, VS Code Copilot) or free API keys in gitignored `clients/.ovs_ai_config.json` unlocks visual frame inspection, bespoke HTML/CSS/SVG/GSAP motion design, and iterative `v1 → v2 → v3` QA.

> *(The retired browser UI from earlier releases is permanently preserved in Git history at tag **`v7.5.0-last-ui`**.)*

## What's New in `v8.2–v8.5`
- **Plan-First + Visual Storyboard (`ovs.py plan`):** Understands raw video first (type, mood, face box, top-edge badge, beats, B-roll matches) and outputs `pre_edit_plan.json`, `PRE_EDIT_PLAN.md`, `STORYBOARD.md`, `STORYBOARD_FRAMES.jpg`, and offline zero-server **`STORYBOARD_REVIEW.html`** before rendering a single frame.
- **Expert Human-Editor Suite (`src/planning/`):**
  - **Taste Memory (`taste`):** Learns automatically from your approved plan diffs (`draft_baseline.json` → `--approve`).
  - **Editorial Cuts (`cut-plan`):** Retake/false-start detection, filler micro-cuts, and J/L-cut seam planning.
  - **Smart Tracker & Safe-Zones (`track`):** EMA-smoothed tracking, stillness beats, collision solver, and `9:16` / `1:1` / `16:9` reframe specs.
  - **Shoot Folder Assembler (`assemble`):** Multi-clip quality scoring, best-take selection, semantic B-roll matching & `color-match` commands.
  - **Retention & A/B Hooks (`retention`):** 0–100 hook scorer, dead-stretch audit, and grounded A/B hook variants.
  - **Timestamped Revision Patcher (`revise`):** Apply notes like `"at 0:08 calm the zoom and use dissolve"` surgically to `v{N+1}` + Taste Memory.
  - **Batch / Series Planner (`series-plan`):** Consistent brand look across 2–20 episodes with rotated hook framing, layout, and easing.
- **De-AI / Human-Realism Suite (`src/qc/`):**
  - **AI-Tell Auditor (`ai-tell-check`):** 0–100 Human-Realism Score + restraint budget (~80% straight cuts), meaning-driven caption emphasis, SFX jitter, organic timing/easing variance, footage-native palette sampling, wet/dry RNNoise (`0.68`), and skin-safe LUT blend (`0.52`).
  - **Cut-on-Action Snapper (`action-snap`):** Nudges visual cuts (`±150ms`) onto motion peaks.
  - **Finishing QC (`finish-qc`):** Safe-zone, intelligibility, `grain=0`, lip-sync PTS, flicker, and skin-tone checks.
- **Execution Bridge & Delivery:**
  - `blueprint` (Expert HyperFrames + GSAP mode) & `produce` (fast rough-cut mode) consume `pre_edit_plan.json` directly, embedding script-driven SVG/GSAP **`motion-blocks`**, **`voice-polish`** (RNNoise wet/dry + breath limiter), and **`bilingual`** (English/Hindi/Hinglish) line wrapping.
  - **`multi-export`** (`9:16`/`1:1`/`16:9` + A/B hook cuts) & **`publish-pack`** (`SRT`, `VTT`, YouTube chapters, grounded platform copy).

## Quick Start (Plan → Review/Approve → Render)
```bash
# 1. Understand raw video & build edit plan + visual storyboard
python ovs.py plan --video "clients/<client>/01_raw_uploads/<ep>/raw.mp4" --prompt "Clean tech explainer"

# 2. Tweak (or use `ovs.py revise`) & approve (auto-saves Taste Memory!)
python ovs.py plan --plan "<pre_edit_plan.json>" --caption glass_pill --caption-type phrase_block --focus top_badge_locked --approve

# 3A. Render in Expert Bespoke Mode (HyperFrames + GSAP — unlimited craft)
python ovs.py blueprint --video "clients/<client>/01_raw_uploads/<ep>/raw.mp4" --plan "<pre_edit_plan.json>"

# 3B. Or fast rough-cut preview (FFmpeg + ASS)
python ovs.py produce --video "clients/<client>/01_raw_uploads/<ep>/raw.mp4" --plan "<pre_edit_plan.json>" --mode preview

# 4. Multi-aspect exports + publish pack
python ovs.py multi-export --video "<final.mp4>" --plan "<pre_edit_plan.json>" --out-dir "<deliv>/multi_export"
python ovs.py publish-pack --plan "<pre_edit_plan.json>" --out-dir "<deliv>/publish_pack"
```

## Creative Catalog (`python ovs.py presets`)
- **15 Caption Styles (+ Auto):** `hormozi_pop`, `beast_bold`, `reel_bounce`, `karaoke_highlight`, `stacked_punch`, `bold_creator`, `glass_pill`, `editorial_frameless`, `two_tone_editorial`, `outline_ghost`, `neon_glow`, `cinema_subtitle`, `typewriter_doc`, `minimal_mono`, `split_accent`
- **6 Caption Types (+ Auto):** `word_pop`, `karaoke_sweep`, `phrase_block`, `line_subtitle`, `kinetic_stack`, `dual_highlight`
- **12 Spatial Placements (+ Auto):** `behind_actor` *(3D `rembg` ONNX)*, `curved_arc`, `curved_under`, `above_head` *(YuNet)*, `chin_track` *(YuNet)*, `side_callout`, `left_stack`, `right_stack`, `diagonal_tilt`, `hook_to_bottom`, `top_banner`, `safe_bottom`
- **7 Camera Styles & 6 Focus Modes (+ Auto):** `snap_hook_zoom`, `punch_zoom`, `ken_burns_push`, `handheld_doc`, `orbit_drift`, `calm_tripod` · `face_eyes`, `top_badge_locked`, `product_center`, `rule_of_thirds_left/right`, `wide_full_frame`
- **18 Optical Transitions & 7 Animation Presets (+ Auto)** + **5 B-Roll Layouts (+ Auto)**

## Folder Structure
See [docs/FOLDER_GUIDE.md](docs/FOLDER_GUIDE.md) for the full `v8.5.0` repository layout (`src/core`, `src/planning`, `src/qc`, `src/audio`, `src/graphics`, `src/media`, `src/ads`, `src/agency`, `workspace_template/`) and canonical gitignored `clients/` layout.

## Setup — Just Tell Your AI *"Install it"* (No Installer Scripts!)
Open this folder in **Antigravity**, **VS Code (Copilot)**, **Claude Code**, or **Cursor** and say **"Install it"**. Your AI reads [AGENTS.md](AGENTS.md), checks `python ovs.py toolchain`, creates `.venv`, installs `requirements-core.txt`, installs missing CLI tools (`ffmpeg`, etc.), downloads CC0 models (`python ovs.py download`), and verifies with `python ovs.py doctor`.

Manual one-liner (optional):
```bash
python -m venv .venv && .venv/bin/pip install -r requirements-core.txt && python ovs.py download && python ovs.py doctor
```

## Verify
```bash
python ovs.py test && python ovs.py hygiene
```

See [AGENTS.md](AGENTS.md) and [.agents/skills/open-video-studio/SKILL.md](.agents/skills/open-video-studio/SKILL.md) for the full Antigravity editing playbook.

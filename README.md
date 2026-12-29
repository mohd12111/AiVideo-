# Open Video Studio v8.6.0 — Plan-First, Agent-First 4K Video Engine

**Zero in-browser video editing. Zero paid APIs required.** Built to run directly inside **Antigravity**, **Claude Code**, **Cursor**, **VS Code**, or any **Terminal** (Windows, macOS & Linux) with real local `FFmpeg`, `OpenCV YuNet`, `rembg (ONNX)`, `RNNoise`, `faster-whisper`, `librosa`, `HyperFrames`, and `Blender 5.3` — plus a lightweight **local read-only Upload, Preview, Export & Quotation Dashboard** (`python ovs.py dashboard`).

## How It Works

![Open Video Studio v8.6 — 5-Step Video Production Workflow](docs/assets/workflow_how_it_works.jpg)

1. **Add Raw Video** — drop clips into `clients/<client>/01_raw_uploads/<ep>/` (or via `python ovs.py dashboard`).
2. **Plan & Storyboard** — `python ovs.py plan` analyzes the footage, speech, faces, top-edge badges, and B-roll to produce `pre_edit_plan.json`, `PRE_EDIT_PLAN.md`, `STORYBOARD.md`, `STORYBOARD_FRAMES.jpg`, and offline `STORYBOARD_REVIEW.html`.
3. **De-AI & Approve** — review the 0–100 **Human-Realism / AI-Tell Score**, tweak with `ovs.py revise`, and run `--approve` (automatically remembered in **Taste Memory**!).
4. **4K Render** — run `ovs.py blueprint` (Expert HyperFrames + SVG/GSAP mode) or `ovs.py produce` (fast FFmpeg rough-cut mode), then inspect `*_QA_SHEET.jpg`.
5. **Export, Publish & Quote** — package `multi-export` (`9:16` / `1:1` / `16:9` + A/B hooks), `publish-pack` (`SRT`, `VTT`, chapters, copy), and printable client quotations in **INR (`₹`)** or **USD (`$`)** with GST (`ovs.py quote`).

---

## Before & After Video Editing *(Illustrative Examples)*

> *Visual examples illustrating the target skin-safe color grade, subtle vignette, editorial glass captions, and minimalist spec callout approach.*

### Talking-Head Reel (Flat Raw Log → Warm Skin-Safe Grade + Glass Caption Pill)
![Before and After Talking-Head Video Edit](docs/assets/before_after_talking_head.jpg)

### Product Showcase Reel (Raw Handheld → Commercial Grade + Motion Spec Callout)
![Before and After Product Reel Video Edit](docs/assets/before_after_product_reel.jpg)

---

## Local Dashboard & Quotation Maker (`v8.6.0`)

Launch a **local-only (`127.0.0.1`)** companion UI to upload raw footage, inspect plans/storyboards/QA sheets, scrub previews & final MP4s (HTTP `206` byte-range streaming), copy exact CLI commands, and generate **printable A4/PDF client quotations** — **with zero in-browser video editing**.

### Plan & Storyboard View (Read-Only)
![Open Video Studio Dashboard — Plan & Storyboard View](docs/assets/dashboard_plan_storyboard.png)

### Pricing & Quotation Maker (INR `₹` / USD `$` · GST · Add-Ons · Discounts)
![Open Video Studio Dashboard — Pricing & Quotation Maker](docs/assets/dashboard_pricing_quotes.png)

```bash
# Launch local Upload / Preview / Export / Quotes Dashboard (no editing in browser)
python ovs.py dashboard --port 8765

# Or generate a printable client quotation directly from CLI
python ovs.py quote --client acme --package reel_pro_bespoke --qty 4 --addons multi_aspect,thumbnails --currency INR --gst 18
```

---

## What's Inside (`v8.2–v8.6`)
- **Plan-First + Visual Storyboard (`ovs.py plan`):** `pre_edit_plan.json`, `PRE_EDIT_PLAN.md`, `STORYBOARD.md`, `STORYBOARD_FRAMES.jpg`, and offline zero-server `STORYBOARD_REVIEW.html`.
- **Expert Human-Editor Suite (`src/planning/`):**
  - `taste` (**Taste Memory** — learns from your approved plan diffs)
  - `cut-plan` (**Editorial Cuts** — retakes, filler micro-cuts & J/L-cuts)
  - `track` (**Smart Tracker & Safe-Zones** — EMA-smoothed tracking, stillness beats, collision solver & `9:16`/`1:1`/`16:9` reframe)
  - `assemble` (**Shoot Folder Assembler** — best-take selection, semantic B-roll matching & `color-match` commands)
  - `retention` (**Retention & A/B Hooks** — 0–100 hook score, dead-stretch audit & grounded A/B hook variants)
  - `revise` (**Timestamped Revision Patcher** — `"at 0:08 calm the zoom and use dissolve"` → surgical `v{N+1}` patch)
  - `series-plan` (**Batch Series Planner** — consistent brand look with rotated hooks, layouts & easing)
- **De-AI / Human-Realism Suite (`src/qc/`):**
  - `ai-tell-check` (0–100 Human-Realism Score, ~80% straight-cut restraint budget, meaning-driven caption emphasis, SFX jitter, RNNoise wet/dry `0.68`, skin-safe LUT blend `0.52`, footage-native palette)
  - `action-snap` (cut-on-action motion-peak snapper `±150ms`)
  - `finish-qc` (safe zones, intelligibility, `grain=0`, lip-sync PTS, flicker & skin-tone checks)
- **Execution, Delivery & Client Billing:**
  - `motion-blocks` (script-driven SVG/GSAP stat rings, bars & step trackers), `voice-polish` (pitch-aware EQ + breath limiter), `bilingual` (English/Hindi/Hinglish), `multi-export`, `publish-pack`
  - **`dashboard`** (read-only intake/preview/export/quotes UI) & **`quote`** (INR/USD printable A4/PDF quotation maker with GST, discounts, add-ons & advance split)

> *(The retired browser **editing** UI from earlier releases is permanently preserved in Git history at tag **`v7.5.0-last-ui`**.)*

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
- **7 Camera Styles & 6 Focus Modes (+ Auto)** · **18 Optical Transitions** · **7 Animation Presets** · **5 B-Roll Layouts**

## Setup — Just Tell Your AI *"Install it"* (No Installer Scripts!)
Open this folder in **Antigravity**, **VS Code (Copilot)**, **Claude Code**, or **Cursor** and say **"Install it"**. Your AI reads [AGENTS.md](AGENTS.md), checks `python ovs.py toolchain`, creates `.venv`, installs `requirements-core.txt`, installs missing CLI tools (`ffmpeg`, etc.), downloads CC0 models (`python ovs.py download`), and verifies with `python ovs.py doctor`.

## Verify
```bash
python ovs.py test && python ovs.py hygiene
```

See [docs/FOLDER_GUIDE.md](docs/FOLDER_GUIDE.md), [docs/ROADMAP.md](docs/ROADMAP.md), [AGENTS.md](AGENTS.md), and [.agents/skills/open-video-studio/SKILL.md](.agents/skills/open-video-studio/SKILL.md).

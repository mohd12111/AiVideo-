# Agent Guide — Open Video Studio v8.0.0 (Agent-First, Zero Install Scripts, Zero UI)

Instructions for AI coding agents (**Antigravity**, **Claude Code**, **Cursor**, **VS Code Copilot**) working inside this repository.

## When the User Says "Install it" (No `.bat` / `.sh` Installer Scripts!)
Install directly using the user's shell (`winget` on Windows, `brew` on macOS, `apt` on Linux):
1. Check what is already installed: `python ovs.py toolchain` (and `python ovs.py doctor --no-write-profile`).
2. Create/activate `.venv` (Python 3.10+) and install packages:
   - Core (required): `pip install -r config/requirements/requirements-core.txt`
   - Optional (as needed): `-r config/requirements/requirements-transcribe.txt`, `-r config/requirements/requirements-cutout.txt`, `-r config/requirements/requirements-audio.txt`
3. Install missing CLI tools if approved: `ffmpeg` (required), `auto-editor`, `imagemagick`, `inkscape`, `blender`, `yt-dlp`, plus optional `node` + `hyperframes`.
4. Download free CC0 local models (`YuNet` face detector + `RNNoise` `sh.rnnn`): `python ovs.py download`.
5. Verify everything passes: `python ovs.py toolchain` & `python ovs.py doctor --no-write-profile`.

## Core Rules
1. **100% local, zero-token, zero in-browser editor:** Browser/GUI editing Studio (`src/studio/`) was retired in `v8.0.0` (preserved at Git tag `v7.5.0-last-ui`). Edit strictly via `python ovs.py <command>` + direct visual frame inspection (`read_file`). *(Optional opt-in companion `python ovs.py dashboard`: local **read-only** Upload / Preview / Final-Export & Quotation Dashboard — strictly NO editing in the browser.)*
2. **Universal (product-agnostic):** Every preset, blueprint, and template must work for **any product or business** — zero private client names, logos, or hardcoded drive paths.
3. **Zero fabricated ad claims:** Ad copy, ratings, prices, and trust facts come strictly from the user's `ad_brief.json`.
4. **Canonical `clients/` layout:** Resolve every project path through `src/core/paths.py` (`clients/<client>/{01_raw_uploads,assets,02_auto_workspace,03_final_deliveries}`).
5. **Clarity, 4K & Auto-Versioning first:** Preserve native/4K resolution & source FPS, default grain to `0`, avoid silent upscaling, and ALWAYS allocate new revisions through `src/core/versioning.py` (`v1 -> v2 -> v3`, never overwrite!).
6. **Plan & Storyboard first, then direct visual QA:** Before rendering any raw video, run `python ovs.py plan --video "<raw.mp4>" --prompt "<direction>"` to understand the footage and produce `pre_edit_plan.json`, `PRE_EDIT_PLAN.md`, `STORYBOARD.md`, and `STORYBOARD_FRAMES.jpg` (caption styles/types/placements, B-roll, camera motion & focus, transitions, animations, grade, audio & export settings). Review/approve with the user (`--approve`), then pass `--plan` into `blueprint` or `produce`. After every render, inspect `*_QA_SHEET.jpg` and `CINE_SCORE_OVERLAY.png` directly via `read_file` before claiming completion. See [.agents/skills/open-video-studio/SKILL.md](.agents/skills/open-video-studio/SKILL.md).
7. **Always use `python ovs.py <command>`:**
   - **Primary Agent-First:** `plan` *(Plan-First video understanding, edit plan & visual storyboard)*, `blueprint`, `studio-render` *(Expert Bespoke HTML/CSS/SVG/GSAP Mode — zero template ceiling!)*, `produce` *(fast rough cuts, supports `--plan` / `--plan-first`)*, `dashboard` *(local read-only Upload / Preview / Export / Quotes UI)*, `quote` *(INR/USD printable quotation maker)*, `style-learn`, `stock`, `presets`, `toolchain`
   - **Expert Human-Editor & De-AI Suite (`v8.3–v8.6`):** `taste`, `cut-plan`, `track`, `assemble`, `retention`, `revise` *(timestamped patcher + taste learn)*, `series-plan` *(batch episode planner)*, `review-html` *(offline single-file reviewer)*, `sound-plan`, `voice-polish` *(RNNoise wet/dry + breath limiter)*, `bilingual`, `motion-blocks` *(script-driven SVG/GSAP blocks)*, `action-snap` *(cut-on-action snapper)*, `multi-export` *(`9:16`/`1:1`/`16:9` + A/B hooks)*, `publish-pack` *(SRT/VTT, chapters, copy)*, `finish-qc`, `ai-tell-check`
   - **Core & QA:** `doctor`, `download`, `edit`, `understand`, `script-plan`, `story-edit`, `direct`, `cine-score`, `learn`, `qa`, `audit-source`, `trace-quality`, `vmaf`, `test`, `hygiene`
   - **Media & Motion:** `merge`, `export-master`, `actor-restore`, `color-match`, `film-look`, `scopes`, `speed-ramp`, `animate`, `camera-op`, `transition`, `polish`, `cutout`, `edl`, `proxy`
   - **Audio & Spatial Graphics:** `transcribe`, `beats`, `mix`, `cinema-mix`, `audio-repair`, `trim-silence`, `captions`, `spatial-captions`, `element`, `preview-styles`, `face-safe`, `parallax`
   - **Ads & Agency:** `ad-analyze`, `ad-make`, `client`, `draft-review`, `safezone`, `thumbnail`, `revisions`, `license-manifest`, `project-sheet`, `deliver`, `quote`
8. **Never commit private media or keys:** `clients/`, `tools/`, binaries (`.mp4/.wav/.mp3/.hdr/.onnx/.rnnn`), and `.env` are gitignored and enforced by `tests/check_repo_hygiene.py`.

## Repository Map (`v8.6.0`)
```text
ovs.py                       # Unified Agent-First CLI (zero in-browser editor, zero installer scripts)
.agents/skills/              # open-video-studio/SKILL.md (Antigravity playbook)
.github/copilot-instructions.md  # VS Code Copilot instructions
.vscode/tasks.json           # VS Code one-click Agent-First tasks
src/
  core/                      # produce, bespoke_director, versioning, scene_builder, agent_crew, paths, ...
  planning/                  # edit_planner, taste_memory, editorial_cuts, smart_tracker,
                             # shoot_assembler, retention_editor, revision_patcher, series_planner, review_html
  qc/                        # finishing_qc, human_realism, action_cut_snapper
  dashboard/                 # Local read-only Upload / Preview / Export / Quotes companion (no editing!)
  media/                     # video_pipeline, master_export, color_match, multi_export, ...
  audio/                     # local_transcribe, beat_sync, sfx_mixer, sound_designer, voice_polish, ...
  graphics/                  # captions_builder, bilingual_captions, motion_blocks, spatial_captions, ...
  ads/                       # ad_analyzer, ad_builder
  agency/                    # brand_kit, quotation_maker, review_draft, publish_pack, thumbnail_maker, ...
assets/                      # luts/ (8 .cube), templates/
presets/                     # industry presets, story_arcs/, ad_blueprints/
workspace_template/          # Clean starter layout to copy for new clients
docs/                        # INSTALL, FOLDER_GUIDE, ROADMAP, QUALITY_GUIDE, assets/ (screenshots)
tests/                       # check_repo_hygiene.py, smoke_test.py
```

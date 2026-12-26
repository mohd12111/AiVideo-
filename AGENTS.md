# Agent Guide — Open Video Studio v8.0.0 (Agent-First, Zero Browser UI)

Instructions for AI coding agents (**Antigravity**, **Claude Code**, **Cursor**, **VS Code Copilot**) working inside this repository.

## Core Rules
1. **100% local, zero-token, zero browser UI:** Browser/GUI Studio (`src/studio/`) was retired in `v8.0.0` (preserved at Git tag `v7.5.0-last-ui`). Edit directly via `python ovs.py <command>` + direct visual frame inspection (`read_file`).
2. **Universal (product-agnostic):** Every preset, blueprint, and template must work for **any product or business** — zero private client names, logos, or hardcoded drive paths.
3. **Zero fabricated ad claims:** Ad copy, ratings, prices, and trust facts come strictly from the user's `ad_brief.json` (`ad_builder.py` fails on missing required fields unless `--allow-placeholders` is explicitly passed).
4. **Canonical `clients/` layout:** Resolve every project path through `src/core/paths.py` (`clients/<client>/{01_raw_uploads,assets,02_auto_workspace,03_final_deliveries}`).
5. **Clarity, 4K & Auto-Versioning first:** Preserve native/4K resolution & source FPS, default grain to `0`, avoid silent upscaling, and ALWAYS allocate new revisions through `src/core/versioning.py` (`v1 -> v2 -> v3`, never overwrite!).
6. **Direct visual QA:** After every render, inspect the generated `*_QA_SHEET.jpg` and `CINE_SCORE_OVERLAY.png` directly via `read_file` before claiming completion. See [.agents/skills/open-video-studio/SKILL.md](.agents/skills/open-video-studio/SKILL.md).
7. **Always use `python ovs.py <command>`:**
   - **Primary Agent-First:** `produce`, `style-learn`, `presets`, `toolchain`
   - **Core & QA:** `doctor`, `download`, `edit`, `understand`, `script-plan`, `story-edit`, `direct`, `cine-score`, `learn`, `qa`, `audit-source`, `trace-quality`, `vmaf`, `test`, `hygiene`
   - **Media & Motion:** `merge`, `export-master`, `actor-restore`, `color-match`, `film-look`, `scopes`, `speed-ramp`, `animate`, `camera-op`, `transition`, `polish`, `cutout`, `edl`, `proxy`
   - **Audio & Spatial Graphics:** `transcribe`, `beats`, `mix`, `cinema-mix`, `audio-repair`, `trim-silence`, `captions`, `spatial-captions`, `element`, `preview-styles`, `face-safe`, `parallax`
   - **Ads & Agency:** `ad-analyze`, `ad-make`, `client`, `draft-review`, `safezone`, `thumbnail`, `revisions`, `license-manifest`, `project-sheet`, `deliver`
8. **Never commit private media:** `clients/`, `tools/`, `deliveries/`, `invoices/`, `assets/{models,hdri,audio}/`, binaries (`.mp4/.wav/.mp3/.hdr/.onnx/.rnnn`), and `.env` are gitignored and enforced by Git-backed `tests/check_repo_hygiene.py`.

## Repository Map (`v8.0.0`)
```text
ovs.py                       # Unified Agent-First CLI (53 commands + presets/toolchain)
.agents/skills/              # open-video-studio/SKILL.md Antigravity direct-edit playbook
Setup_Open_Video_Studio.bat  # One-click local dependency installer (no browser!)
src/
  core/                      # produce, versioning, scene_builder, agent_crew, vision_reviewer,
                             # creative_presets, style_learner, stock_media, toolchain_runner,
                             # pipeline_runner, cinematography_qa, paths, hq_config, doctor, ...
  media/                     # video_pipeline, master_export, actor_restore, color_match,
                             # film_emulation, scopes_qc, speed_ramp, cinema_transitions, ...
  audio/                     # local_transcribe, beat_sync, sfx_mixer, cinema_audio, audio_repair
  graphics/                  # captions_builder (15 styles + dynamic ASS), spatial_captions
                             # (behind_actor rembg, curved arcs, YuNet head/chin), element_builder, ...
  ads/                       # ad_analyzer, ad_builder
  agency/                    # brand_kit, review_draft, safezone_proof, thumbnail_maker, ...
assets/                      # luts/ (8 .cube), templates/
presets/                     # industry presets, story_arcs/, ad_blueprints/
docs/                        # INSTALL, FOLDER_GUIDE, QUALITY_GUIDE, AGENCY_WORKFLOW, ...
tests/                       # check_repo_hygiene.py, smoke_test.py
```

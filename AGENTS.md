# Agent Guide — Open Video Studio v5.0.0

Instructions for AI coding agents (**Antigravity**, **Cursor**, **Claude Code**, **VS Code Copilot**) working inside this repository.

## Core Rules
1. **100% local & zero-token:** Never add paid cloud APIs or telemetry keys.
2. **Universal (product-agnostic):** Every preset, blueprint, and template must work for **any product or business** — zero private client names, logos, or hardcoded drive paths.
3. **Zero fabricated ad claims:** Ad copy, ratings, prices, and trust facts come strictly from the user's `ad_brief.json` (`ad_builder.py` fails on missing required fields unless `--allow-placeholders` is explicitly passed).
4. **Canonical `clients/` layout:** Resolve every project path through `src/core/paths.py` (`clients/<client>/{01_raw_uploads,assets,02_auto_workspace,03_final_deliveries}`). Never create legacy root `01_raw_uploads/`..`07_final_exports/` folders.
5. **Clarity & 4K first:** Preserve native/4K resolution & source FPS, default grain to `0`, avoid silent upscaling of sub-1080p footage, and verify output sharpness with `trace-quality` / `qa --ref`.
6. **Always use `python ovs.py <command>`** (`51` commands across CMD, PowerShell, VS Code, Antigravity, macOS & Linux):
   - **Core, Brain & Crew:** `doctor`, `download`, `edit`, `understand`, `script-plan`, `story-edit`, `direct`, `cine-score`, `learn`, `qa`, `audit-source`, `trace-quality`, `vmaf`, `studio`, `test`, `hygiene`
   - **Media & Motion:** `merge`, `export-master`, `actor-restore`, `color-match`, `film-look`, `scopes`, `speed-ramp`, `animate`, `camera-op`, `transition`, `polish`, `cutout`, `edl`, `proxy`
   - **Audio & Graphics:** `transcribe`, `beats`, `mix`, `cinema-mix`, `audio-repair`, `trim-silence`, `captions`, `element`, `preview-styles`, `face-safe`, `parallax`
   - **Ads & Agency:** `ad-analyze`, `ad-make`, `client`, `draft-review`, `safezone`, `thumbnail`, `revisions`, `license-manifest`, `project-sheet`, `deliver`
7. **Never commit private media:** `clients/`, `tools/`, `deliveries/`, `invoices/`, `assets/{models,hdri,audio}/`, binaries (`.mp4/.wav/.mp3/.hdr/.onnx/.rnnn`), and `.env` are gitignored and enforced by Git-backed `tests/check_repo_hygiene.py`.

## Final Repository Map
```text
ovs.py                       # Unified CLI (39 commands)
requirements-*.txt           # Modular deps: core, transcribe, cutout, audio
install/                     # install.ps1, install.sh, install.bat, install_ai_quality.*, install_face_restore.*
.vscode/                     # One-click tasks & recommended extensions
src/
  core/                      # paths, hq_config, doctor, download_assets, auto_edit, qa_report,
                             # source_audit, quality_trace, quality_score
  media/                     # video_pipeline, master_export, actor_restore, color_match, film_emulation,
                             # scopes_qc, speed_ramp, cinema_transitions, local_polish, local_cutout, export_otio, proxy_gen
  audio/                     # local_transcribe, beat_sync, sfx_mixer, cinema_audio
  graphics/                  # captions_builder, face_safe_zones, parallax_depth, blender_product_3d
  ads/                       # ad_analyzer, ad_builder
  agency/                    # brand_kit, review_draft, safezone_proof, thumbnail_maker,
                             # revision_log, license_manifest, project_sheet, delivery_pack
  studio/                    # studio_app, jobs (SQLite), media_stream (206), pipeline_runner, ui/{index,modules_data,styles,app}
presets/                     # 6 industry presets, 4 story_arcs/, 5 ad_blueprints/
assets/                      # luts/ (8 .cube), templates/{general,cinema,ads,commercial}/
docs/                        # INSTALL, FOLDER_GUIDE, QUALITY_GUIDE, AGENCY_WORKFLOW, PRESETS, HARDWARE_GUIDE, TROUBLESHOOTING
tests/                       # check_repo_hygiene.py (git ls-files), smoke_test.py
```

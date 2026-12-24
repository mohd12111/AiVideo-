# Agent Guide — Open Video Studio v2.0

Instructions for AI coding agents (**Antigravity**, **Cursor**, **Claude Code**, **VS Code Copilot**) working inside this repository.

## Core Rules
1. **100% local & zero-token:** Never add paid cloud APIs or telemetry keys.
2. **Universal (product-agnostic):** Every preset, blueprint, and template must work for **any product or business** — zero private client names, logos, or hardcoded drive paths.
3. **Zero fabricated ad claims:** Ad copy, ratings, prices, and trust facts come strictly from the user's `ad_brief.json`.
4. **Always use `python ovs.py <command>`** (works identically across CMD, PowerShell, VS Code, Antigravity, macOS & Linux):
   - `doctor`, `download`, `studio`, `test`, `hygiene`
   - **Film & Quality:** `edit`, `audit-source`, `actor-restore`, `export-master`, `vmaf`, `color-match`, `film-look`, `scopes`, `speed-ramp`, `transition`, `cinema-mix`, `parallax`, `qa`, `edl`
   - **Ads:** `ad-analyze`, `ad-make`
   - **Blocks:** `merge`, `polish`, `cutout`, `transcribe`, `beats`, `mix`, `captions`, `face-safe`
5. **Never commit private media:** Root-level `01_raw_uploads/`, `06_previews/`, `07_final_exports/`, binaries (`.mp4/.wav/.mp3/.hdr/.onnx/.rnnn`), and `.env` are gitignored.

## Final Repository Map
```text
ovs.py                       # Unified CLI (38 commands)
install/                     # install.ps1, install.sh, install.bat, install_ai_quality.*, install_face_restore.*
.vscode/                     # One-click tasks & recommended extensions
src/
  core/                      # doctor, download_assets, auto_edit, qa_report
  media/                     # video_pipeline, color_match, film_emulation, scopes_qc,
                             # speed_ramp, cinema_transitions, local_polish, local_cutout, export_otio
  audio/                     # local_transcribe, beat_sync, sfx_mixer, cinema_audio
  graphics/                  # captions_builder, face_safe_zones, parallax_depth, blender_product_3d
  ads/                       # ad_analyzer, ad_builder
  studio/                    # studio_app.py, studio_ui.html (Web Studio v2)
presets/
  *.json                     # 6 universal industry presets
  story_arcs/*.json          # 4 cinema story-arc pacing templates
  ad_blueprints/*.json       # 5 converting direct-response ad blueprints
assets/
  luts/*.cube                # 8 original math-generated cinema 3D LUTs
  templates/general/         # transitions-fx, endcard-template, catalog-2beat
  templates/cinema/          # title-card-cinema, split-comparison, credits-roll
  templates/ads/             # ad-hook-product, ad-cta-endcard, ad-photo-hero-25d
workspace_template/          # Blank 01_raw_uploads/ scaffold (README, brief, ad_brief)
docs/                        # INSTALL, PRESETS, HARDWARE_GUIDE, TROUBLESHOOTING
tests/                       # check_repo_hygiene.py, smoke_test.py
```

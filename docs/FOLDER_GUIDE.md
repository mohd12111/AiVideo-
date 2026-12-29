# Folder Structure Guide (`v8.5.0` — Proper Modular Layout, Zero Browser UI)

## 1. Repository Layout
```text
ovs.py                       # Unified Agent-First CLI entry point (zero UI, zero server)
AGENTS.md                    # AI coding agent instructions (Antigravity, Claude Code, Cursor, Copilot)
.agents/skills/              # open-video-studio/SKILL.md playbook
src/
  core/                      # Runtime, paths, versioning, presets, director, produce, bespoke_director
  planning/                  # Plan-First Storyboard & Editorial Intelligence
    edit_planner.py          #   plan + storyboard + diagnostics orchestrator
    taste_memory.py          #   learns from approved plan diffs
    editorial_cuts.py        #   retakes, filler micro-cuts & J/L-cuts
    smart_tracker.py         #   EMA tracking, safe-zone solver & 9:16/1:1/16:9 reframe
    shoot_assembler.py       #   multi-clip best-take assembly & semantic B-roll
    retention_editor.py      #   hook score, dead-stretch audit & A/B hooks
    revision_patcher.py      #   timestamped notes -> surgical v{N+1} patch + taste learn
    series_planner.py        #   batch multi-episode planner (brand consistency + variety)
    review_html.py           #   offline zero-server single-file STORYBOARD_REVIEW.html
  qc/                        # Quality & Human-Realism Verification
    finishing_qc.py          #   safe zones, intelligibility, grain=0, lip-sync, flicker & skin QC
    human_realism.py         #   De-AI restraint pass & 0-100 AI-tell auditor
    action_cut_snapper.py    #   cut-on-action motion-peak snapper (±150ms)
  audio/                     # Voice repair, beats, mix, sound_designer & voice_polish
  graphics/                  # Captions, bilingual_captions, motion_blocks, spatial & Blender 3D
  media/                     # Color match, film look, scopes, transitions & multi_export
  ads/                       # Universal Converting Ads Engine
  agency/                    # Brand kit, review drafts, thumbnails, licenses & publish_pack
assets/                      # Shared CC0 assets (luts/, templates/)
presets/                     # Industry presets, story_arcs/, motion_styles/, ad_blueprints/
docs/                        # INSTALL, FOLDER_GUIDE, QUALITY_GUIDE, AGENCY_WORKFLOW, ...
tests/                       # smoke_test.py & check_repo_hygiene.py
workspace_template/          # Clean starter layout to copy for any new client
```

## 2. Canonical Client Layout (`clients/` — gitignored!)
Every CLI command resolves project paths strictly through **`src/core/paths.py`**:

```text
clients/                               # Strictly local & gitignored (never committed!)
  .ovs_ai_config.json                  # Optional free AI API keys
  .ovs_stock_config.json               # Optional stock keys (Openverse/Wikimedia/NASA built-in)
  .ovs_stock_cache/                    # 24h local stock response cache
  <client_slug>/
    brand.json                         # Brand name, colors, CTA, spelling fixes & profile
    learned_style.json                 # Extracted LUT, captions, camera, tx, LUFS & BPM
    taste_memory.json                  # Learned preferences from YOUR approved plan diffs
    assets/
      logos/                           # Client logos
      broll/                           # Script-matched B-roll + licenses + rejected.json
      style_references/                # Optional reference videos for style-learn
    01_raw_uploads/<episode>/          # Drop raw camera footage, photos, audio & brief.json
    02_auto_workspace/
      merged/<episode>/                # Auto-versioned cuts ({stem}_v{N}_CUT.mp4)
      previews/<episode>/              # Watermarked drafts ({stem}_v{N}_PREVIEW_WM.mp4)
      scenes/<stem>_v{N}_studio/       # Editable HyperFrames + GSAP project
      analysis_and_scripts/<episode>/  # pre_edit_plan.json, PRE_EDIT_PLAN.md, STORYBOARD.md,
                                       # STORYBOARD_FRAMES.jpg, STORYBOARD_REVIEW.html,
                                       # draft_baseline.json, plan_history/, FINISHING_QC.md,
                                       # HUMAN_REALISM_REPORT.md, *_QA_SHEET.jpg
    03_final_deliveries/<episode>/     # Clean final masters ({stem}_v{N}_FINAL.mp4),
                                       # thumbnails/, multi_export/ & publish_pack/
```

## Quick Commands
```bash
python ovs.py plan --video "clients/<c>/01_raw_uploads/<ep>/raw.mp4" --prompt "Clean explainer"
python ovs.py revise --plan "<pre_edit_plan.json>" --note "at 0:08 calm the zoom and use dissolve" --approve
python ovs.py blueprint --video "clients/<c>/01_raw_uploads/<ep>/raw.mp4" --plan "<pre_edit_plan.json>"
python ovs.py multi-export --video "<final.mp4>" --plan "<pre_edit_plan.json>" --out-dir "<deliv>/multi_export"
python ovs.py publish-pack --plan "<pre_edit_plan.json>" --out-dir "<deliv>/publish_pack"
python ovs.py series-plan "clients/<c>/01_raw_uploads/<batch>" --prompt "Consistent series"
python ovs.py test && python ovs.py hygiene
```

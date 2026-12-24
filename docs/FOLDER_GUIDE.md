# Folder Guide

Open Video Studio keeps **client work** cleanly separated inside `clients/` — zero cluttering `01..07` folders at the repo root!

## 1. Per-Client Workspace (`clients/` — Gitignored & Private)
```text
clients/
  <client_slug>/
    01_raw_uploads/<project>/      <- Drop raw clips, photos & brief here
    assets/logos/                  <- Client light/dark logos & brand B-roll
    02_auto_workspace/             <- Auto-created working files
      merged_rough_cuts/
      analysis_and_scripts/
      project_scenes/
      previews/
    03_final_deliveries/<project>/ <- Final approved MP4s, covers & Delivery ZIP
    brand.json                     <- Saved brand colors, LUT, loudness & CTA
    README.txt
```

Create a new client and project in one command:
```bash
python ovs.py client init acme_cafe --name "Acme Cafe" --preset food_beverage --accent "#d9a441" --cta "ORDER NOW"
python ovs.py client new-project acme_cafe promo_reel_01
```

## 2. Shared Studio Engine
| Folder / File | Purpose |
| --- | --- |
| `ovs.py` | Unified cross-platform CLI entrypoint |
| `Start_Video_Studio.bat` / `start_studio.sh` | Local Web Studio UI (Film + Ads modes) |
| `src/` | Modules (`core`, `media`, `audio`, `graphics`, `ads`, `agency`, `studio`) |
| `presets/` | 6 industry presets, 4 `story_arcs/`, 5 `ad_blueprints/` |
| `assets/` | Shared engine assets: `luts/`, `templates/`, plus downloaded `models/`, `hdri/`, `audio/` |
| `install/` | One-command installers & device-aware AI quality setup |
| `docs/` | Setup, agency workflow, quality, presets, hardware & troubleshooting guides |
| `tests/` | Hygiene leak scanner & automated synthetic smoke tests |

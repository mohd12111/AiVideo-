# Folder Guide (`v3.3.0`)

Open Video Studio uses one canonical **client-first layout** across every CLI tool (`src/core/paths.py`), the Web Studio UI, and the installer — zero root `01..07` clutter!

## 1. Per-Client Workspace (`clients/` — Private & Gitignored)
```text
clients/
  <client_slug>/
    01_raw_uploads/<project>/      <- Drop raw clips, photos & brief/ad_brief here
    assets/logos/                  <- Client light/dark logos & brand B-roll
    02_auto_workspace/             <- Auto-created working files
      merged_rough_cuts/
      analysis_and_scripts/<project>/
      project_scenes/<project>/
      previews/
    03_final_deliveries/<project>/ <- Final approved 4K MP4s, covers & Delivery ZIP
    brand.json                     <- Saved brand colors, LUT, loudness & CTA
    README.txt
```

Create a client and project in one command:
```bash
python ovs.py client init acme_cafe --name "Acme Cafe" --preset food_beverage --accent "#d9a441" --cta "ORDER NOW"
python ovs.py client new-project acme_cafe promo_reel_01
```

## 2. Shared Studio Engine (`39` commands via `python ovs.py`)
| Folder / File | Purpose |
| --- | --- |
| `ovs.py` | Unified cross-platform CLI entrypoint (`39` commands) |
| `Start_Video_Studio.bat` / `start_studio.sh` | Local Web Studio UI (4K default, Film + Ads modes) |
| `src/` | Modules (`core`, `media`, `audio`, `graphics`, `ads`, `agency`, `studio`) |
| `presets/` | 6 industry presets, 4 `story_arcs/`, 5 `ad_blueprints/` |
| `assets/` | Shared engine assets ONLY: `luts/`, `templates/`, plus downloaded `models/`, `hdri/`, `audio/` |
| `requirements-*.txt` | Split dependencies: `core`, `transcribe`, `cutout`, `audio` |
| `install/` | Modular installers & device-aware AI quality/face-restore checks |
| `docs/` | Setup, agency workflow, quality/clarity, presets, hardware & troubleshooting |
| `tests/` | Git-backed hygiene leak scanner & automated synthetic smoke tests |

# Episode Input Folder (`clients/<client>/01_raw_uploads/<episode>/`)

Drop raw footage, photos, audio, and optional briefs here:
- `1.mp4`, `2.mp4`, ... *(raw camera clips in order)*
- `brief.json` *(copy from `brief.template.json`)*
- `ad_brief.json` *(copy from `ad_brief.template.json` — required for `ovs.py ad-make`)*

Outputs are created automatically under `clients/<client>/02_auto_workspace/` and `clients/<client>/03_final_deliveries/<episode>/` with guaranteed **`v1 -> v2 -> v3`** auto-versioning.

# Raw Video Upload Guide (Works for Any Product or Business)

Drop each video's raw clips into its own subfolder. The pipeline merges them in exact order (`1 → 2 → 3`), analyzes every clip, applies natural polish, and builds a preview.

## Folder & File Naming Convention

```text
01_raw_uploads/
├── video_01/
│   ├── 1.mp4          ← plays FIRST
│   ├── 2.mp4          ← plays SECOND
│   ├── 3.mp4          ← plays THIRD
│   └── brief.json     ← optional (copy from brief.template.json)
├── video_02/
│   ├── 1.mov
│   ├── 2.mov
│   └── 3.mov
└── video_03/
    └── ...
```

## Rules
- **Order = number in filename** (`1`, `2`, `3`, ..., `10` — natural numeric sort works even without leading zeros).
- Supported formats: `.mp4`, `.mov`, `.mkv`, `.avi`, `.webm`, `.m4v` (mixed resolutions, FPS, or silent clips are normalized automatically).
- Optional files inside `video_XX/`:
  - `brief.json` — copy `01_raw_uploads/brief.template.json` to pick a preset (`general_clean`, `industrial_mechanical`, `ecommerce_product`, `food_beverage`, `real_estate_local`, `software_saas`), aspect ratio (`16:9`, `9:16`, `1:1`), brand color, and callouts.
  - `notes.txt` — plain-English instructions (e.g., what to highlight, what product/business it's for).
  - `voiceover.wav` / `.mp3` — custom narration audio.
  - `logo.png` — brand logo/watermark.

## Quick Run
```bash
python scripts/auto_edit.py video_01 --preset industrial_mechanical
```
Add `--dry-run`, `--aspect 16:9|9:16|1:1`, `--music path/to/track.mp3`, or `--from-step captions` as needed.

## Where Outputs Go
1. **Analysis report + contact sheets:** `03_analysis_and_scripts\<video_name>\`
2. **Merged rough cut (`1 → 2 → 3`):** `02_merged_rough_cuts\<video_name>_merged.mp4`
3. **Preview render (review before final):** `06_previews\<video_name>_preview.mp4`
4. **Approved final export:** `07_final_exports\`

# Open Video Studio — Roadmap & Plan (`v8.6+`)

> **Core Principle:** All **video editing, planning, cutting, grading, motion design, and QA** stay 100% inside the CLI + AI coding agent workflow (`python ovs.py <command>`). Browser-based *editing* remains permanently retired (`v7.5.0-last-ui`).

---

## Shipped in `v8.6.0` — Local Upload, Preview, Export & Quotation Dashboard (`src/dashboard/`)

A **lightweight, local-only Intake, Delivery & Quotation Companion Dashboard** (`python ovs.py dashboard`) — strictly for **adding raw videos**, **viewing plan/storyboard/QA artifacts**, **watching previews**, **downloading final exports**, and **creating printable INR/USD client quotations** (`python ovs.py quote`).

### Why
- Drag-and-drop intake and visual playback in one place are faster than digging through nested `clients/<client>/02_auto_workspace/...` folders.
- Keeping **zero editing logic** in the browser avoids the brittle rendering, sync, and UI bugs that caused the old Studio editor to be retired in `v8.0.0`.

### Hard Scope Boundary

| Allowed (In Scope) | Explicitly Forbidden (Out of Scope) |
| --- | --- |
| Upload raw video(s), B-roll, `script.txt` & `brief.json` into `clients/<c>/01_raw_uploads/<ep>/` | Any timeline, trimming, cutting, or splicing UI |
| Create/pick `<client>` and `<episode>` folders (canonical `src/core/paths.py`) | Caption style, placement, camera, LUT, or audio editing sliders |
| View read-only status, `PRE_EDIT_PLAN.md`, `STORYBOARD.md`, `STORYBOARD_FRAMES.jpg`, `STORYBOARD_REVIEW.html` | Triggering heavy browser-managed edits or restoring `src/studio/` |
| Play versioned previews (`*_PREVIEW_WM.mp4`) + inspect `*_QA_SHEET.jpg`, `CINE_SCORE_OVERLAY.png`, `FINISHING_QC.md`, `HUMAN_REALISM_REPORT.md` | External cloud hosting, accounts, auth, or paid API dependencies |
| Play & download clean finals (`*_FINAL.mp4`), `multi_export/` (`9:16`, `1:1`, `16:9`, A/B hooks), `thumbnails/`, and `publish_pack/` (`SRT`, `VTT`, chapters, copy) | Overwriting existing raw uploads or final exports (always non-destructive!) |
| One-click **copy** of exact `python ovs.py plan / revise / blueprint / produce` commands for Antigravity / Claude Code / Terminal | Running untrusted shell commands from browser inputs |

### Planned Architecture (Zero Build Step, Zero Editing Endpoints)
```text
src/dashboard/
  __init__.py
  server.py          # Python stdlib / local HTTP server bound strictly to 127.0.0.1
                     # Supports HTTP Range requests for smooth MP4 preview/final scrubbing
                     # Strict path containment inside clients/ (no path traversal)
  static/
    index.html       # Clean single-file HTML/CSS/JS viewer (no npm/React build required)
```
- **Opt-in launch:** `python ovs.py dashboard [--port 8765]` (core CLI stays 100% server-free when not launched).
- **Minimal API surface (read-only except intake upload):**
  - `GET /api/clients` — list client slugs & brand metadata (`brand.json`, `taste_memory.json` summary)
  - `GET /api/clients/<client>/projects` — list episodes with raw files, plan status, scores (hook / realism / cine), previews, and final exports
  - `GET /api/clients/<client>/projects/<ep>` — full read-only artifact manifest (plan JSON, storyboard frames, QA sheets, previews, finals, `multi_export`, `publish_pack`)
  - `POST /api/clients/<client>/projects/<ep>/upload` — save uploaded raw video / B-roll / `script.txt` / optional `brief.json` into canonical `01_raw_uploads/<ep>/` or `assets/broll/` (auto-renames on collision, never overwrites!)
  - `GET /media/<client>/...` — safe Range-capable file serving strictly within `clients/<client>/` (MP4, JPG, PNG, HTML, MD, SRT, VTT)
  - **No edit/render endpoints** (`no /api/edit`, `no /api/cut`, `no /api/render`).

### Copy-Paste Handoff UX
After uploading a raw video, the dashboard displays ready-to-copy commands for the user's AI agent or terminal:
```bash
# 1. Understand video & generate plan + storyboard
python ovs.py plan --video "clients/<client>/01_raw_uploads/<ep>/<file.mp4>" --prompt "<your prompt>"

# 2. Render after reviewing/approving the plan
python ovs.py blueprint --video "clients/<client>/01_raw_uploads/<ep>/<file.mp4>" --plan "<pre_edit_plan.json>"
```

### Verification Plan (When Implemented)
- Unit tests in `tests/smoke_test.py` for:
  - Upload writes into canonical `clients/` layout without overwriting existing files
  - Path traversal rejection (`../` blocked)
  - Listing previews, finals, QA sheets, and plan status accurately
  - Byte-range MP4 serving (`206 Partial Content`)
  - Hygiene check confirming zero editing endpoints and zero private data tracked in Git

---

## Upcoming Engine & Workflow Enhancements (`v8.6+`)
1. **Real FFmpeg Integration Tests in CI** — install `ffmpeg` on `ubuntu-latest` in `.github/workflows/ci.yml` to test real `lut_strength` blends, RNNoise wet/dry, `editorial_cuts --apply`, `multi-export`, and `color-match` filtergraphs on every push.
2. **One-Flag Auto Pre-Pass (`--tighten` & `--mix-sound-plan`)** — wire `editorial_cuts` and `sound_designer` directly into `blueprint` / `produce` as automatic stages.
3. **5-Second Hook Proof Preview (`ovs.py hook-preview`)** — fast low-res render of the opening 5s to verify pacing, caption timing, zoom, and mix before a full 4K render.
4. **Deeper Reference Style Cloning (`style-learn` v2)** — extract shot-length distribution, hard-cut vs. transition ratio, caption margins, and pacing curve.
5. **Plan Version Diff & Rollback (`ovs.py plan-diff` / `rollback`)** — compare any two snapshots in `plan_history/` and restore cleanly.
6. **Cross-Episode B-Roll Dedupe + License Gate** — perceptual-hash dedupe across `series-plan` and license attribution warnings in `finish-qc`.
7. **`CHANGELOG.md` + GitHub Release Tag `v8.5.0`** — formalize `v8.2–v8.5` release notes and tags.

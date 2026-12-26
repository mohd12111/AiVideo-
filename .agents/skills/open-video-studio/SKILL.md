---
name: open-video-studio
description: Agent-First 4K video editing playbook for Open Video Studio v8.0. Use whenever editing, grading, captioning, scoring, or delivering client videos directly inside Antigravity (zero browser UI).
---

# Open Video Studio v8.0 — Antigravity Direct-Edit Playbook

Zero web UI, zero server overhead — **you (Antigravity) are the director, visual critic, and motion designer.**

## Mandatory Quality Workflow (Every Video!)

1. **Read Client Context First**
   - Check `clients/<client>/brand.json` and `clients/<client>/learned_style.json`.
   - If `learned_style.json` is missing and a reference video exists, run:
     `python ovs.py style-learn <client>`

2. **Audit Source Before Editing**
   - Run `python ovs.py audit-source "<raw.mp4>"` and `python ovs.py cine-score --video "<raw.mp4>" --out-dir "<analysis_dir>"`.
   - Preserve native/4K resolution & source FPS (`grain=0`, never silently upscale sub-1080p).

3. **Run One-Command Headless Produce (Auto-Versioned `v1 → v2 → v3`)**
   ```powershell
   python ovs.py produce `
     --video "clients/<client>/01_raw_uploads/<ep>/<raw.mp4>" `
     --prompt "<user creative direction>" `
     --mode preview `
     --caption auto --placement auto --camera auto --tx auto
   ```
   - `auto` automatically engages **Dynamic Auto Multi-Mix** (multiple caption styles, spatial placements, camera motions & optical transitions tailored per scene!).
   - Available explicit flags: **15 captions** (`hormozi_pop`, `beast_bold`, `glass_pill`, `outline_ghost`, `two_tone_editorial`, `neon_glow`, `reel_bounce`, ...), **12 spatial placements** (`behind_actor`, `curved_arc`, `curved_under`, `above_head`, `chin_track`, `side_callout`, `diagonal_tilt`, ...), **7 cameras** (`snap_hook_zoom`, `punch_zoom`, `ken_burns_push`, `handheld_doc`, `orbit_drift`, `calm_tripod`), **18 optical transitions**.
   - Run `python ovs.py presets` to see the exact JSON catalog.

4. **Visually Inspect the REAL Output Frames (Your Superpower!)**
   - **ALWAYS** open the generated `*_QA_SHEET.jpg` and `CINE_SCORE_OVERLAY.png` using `read_file`.
   - Check with your own eyes:
     - Does any title, caption, or B-roll overlap the speaker's face?
     - Are lighting, contrast, sharpness, and color natural?
     - Is audio loudness near `-14 LUFS`?
   - If anything looks weak, patch the exact issue (or write bespoke **HyperFrames** / **Blender 5.3** / **FFmpeg** code!) and re-run to produce `v{N+1}` — **never overwrite prior versions**.

5. **Deliver Clean Master + 3 Face-Scored Thumbnails**
   - Re-run with `--mode final` (or copy the approved clean cut to `clients/<client>/03_final_deliveries/<ep>/{stem}_v{N}_FINAL.mp4`).
   - Generate 3 thumbnails:
     `python ovs.py thumbnail --video "<final.mp4>" --title "<HEADLINE>" --client "<client>" --project "<ep>" --out-dir "<deliv>/thumbnails"`
   - Check `tests/check_repo_hygiene.py` before any git commit — never commit `clients/`, binaries, or keys!

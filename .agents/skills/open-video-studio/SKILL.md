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

## Two Editing Modes — Default to **Expert Bespoke Mode**!

- **Mode A — Bespoke Expert Mode (DEFAULT for every client/hero video — Zero Template Ceiling!)**
  Never settle for fixed dropdown presets! Scaffold an editable **HyperFrames + GSAP** project, **hand-craft custom animations, SVG diagrams, kinetic captions, camera rigs & optical transitions tailored to that exact script**, then check & render:
  ```powershell
  # 1. Scaffold versioned studio project (graded 4K video + RNNoise audio + Whisper word timing + YuNet anchor + DIRECTOR_BRIEF.md)
  python ovs.py blueprint --video "clients/<client>/01_raw_uploads/<ep>/<raw.mp4>" --prompt "<creative direction>"

  # 2. EDIT the HTML/CSS/SVG/GSAP files directly like a senior motion designer!
  #    - index.html                      -> bespoke GSAP camera choreography (zooms, drifts, resets, top-logo safe!)
  #    - compositions/captions.html      -> ONE cohesive caption system suited to the video's brand & cards (vary keyword pop/size/motion inside that ONE family — never randomly jump between mismatched fonts unless asked!)
  #    - compositions/motion_elements.html -> custom animated SVG explainer diagrams, spec cards, comparison splits, counters
  #    - compositions/transitions.html   -> light leaks, radial irises, shutters, film burns, luma dips
  #    (Optional: render Blender 5.3 3D cutaways or verified local photos into assets/ and embed them!)

  # 3. Verify lint + WCAG contrast + face-overlap + craft:
  hyperframes check "<studio_dir>" --json

  # 4. Render versioned preview/final MP4 + QA contact sheet + Cine Score:
  python ovs.py studio-render --project "<studio_dir>" --mode preview
  ```

- **Mode B — Fast Rough-Cut Mode (Quick drafts / batch previews only)**
  ```powershell
  python ovs.py produce `
    --video "clients/<client>/01_raw_uploads/<ep>/<raw.mp4>" `
    --prompt "<user creative direction>" `
    --mode preview `
    --caption auto --placement auto --camera auto --tx auto
  ```
  - Auto-engages **Dynamic Auto Multi-Mix** (multiple caption styles, spatial placements, animated `zoompan` cameras & optical transitions).
  - Unverified stock auto-fetching is **opt-in** (`--fetch-stock`) so blind Whisper words never pull off-topic images. Always visually inspect any fetched stock before rendering!
  - Run `python ovs.py presets` to see the fast-draft catalog.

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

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

2. **Audit Source & Build Plan + Visual Storyboard FIRST**
   - Run `python ovs.py audit-source "<raw.mp4>"` and `python ovs.py cine-score --video "<raw.mp4>" --out-dir "<analysis_dir>"`.
   - Run the Plan-First gate to understand the video, detect face/top-edge badge, match local B-roll, and generate `pre_edit_plan.json`, `PRE_EDIT_PLAN.md`, `STORYBOARD.md`, and `STORYBOARD_FRAMES.jpg`:
     ```powershell
     python ovs.py plan --video "clients/<client>/01_raw_uploads/<ep>/<raw.mp4>" --prompt "<creative direction>"
     ```
   - Inspect `STORYBOARD_FRAMES.jpg` with `read_file`, share `PRE_EDIT_PLAN.md` + `STORYBOARD.md` with the user (caption style, caption type, placement, B-roll, camera motion & focus, transitions, animations, grade, audio & export settings).
   - Tweak any requested setting & approve before rendering:
     ```powershell
     python ovs.py plan --plan "<pre_edit_plan.json>" --caption glass_pill --caption-type phrase_block --focus face_eyes --approve
     ```
   - `ovs.py plan` automatically attaches **Taste Memory**, **Editorial Cuts** (retakes, filler micro-cuts & J/L-cuts), **Keyframed Tracking & `9:16`/`1:1`/`16:9` Safe-Zones**, **Retention & A/B Hook Variants**, **Layered Sound Design** (room tone, micro-SFX, bar-synced music ending), **Bilingual / Hinglish Script Detection**, **De-AI Human-Realism Pass (`ai-tell-check`, 0–100 score)**, and **Pre-Render Finishing QC**.
   - Standalone commands when needed: `taste`, `cut-plan`, `track`, `assemble` *(multi-clip shoot folder!)*, `retention`, `sound-plan`, `bilingual`, `finish-qc`, `ai-tell-check`.
   - Preserve native/4K resolution & source FPS (`grain=0`, never silently upscale sub-1080p).

## Two Editing Modes — Default to **Expert Bespoke Mode**!

- **Mode A — Bespoke Expert Mode (DEFAULT for every client/hero video — Zero Template Ceiling!)**
  Never settle for fixed dropdown presets! Scaffold an editable **HyperFrames + GSAP** project, **hand-craft custom animations, SVG diagrams, kinetic captions, camera rigs & optical transitions tailored to that exact script**, then check & render:
  ```powershell
  # 1. Scaffold versioned studio project consuming your approved pre_edit_plan.json!
  python ovs.py blueprint --video "clients/<client>/01_raw_uploads/<ep>/<raw.mp4>" --plan "<pre_edit_plan.json>"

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
    --plan "<pre_edit_plan.json>" `
    --mode preview
  ```
  - Pass `--plan-first` to generate the plan & storyboard and stop before rendering.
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

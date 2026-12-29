# VS Code Copilot Instructions — Open Video Studio (`v8.5.0`)

Follow [AGENTS.md](../AGENTS.md) and [.agents/skills/open-video-studio/SKILL.md](../.agents/skills/open-video-studio/SKILL.md) as the single source of truth.

Key rules:
- **Zero browser UI & zero install scripts:** Do not recreate `src/studio/`, `.bat`, or `.sh` installers. When asked to *"install it"*, follow the checklist in `AGENTS.md` directly. Run everything through `python ovs.py <command>`.
- **Plan & Storyboard first:** Run `python ovs.py plan --video "<raw.mp4>" --prompt "<direction>"` to understand the video and build `pre_edit_plan.json`, `PRE_EDIT_PLAN.md`, `STORYBOARD.md`, `STORYBOARD_FRAMES.jpg`, and offline `STORYBOARD_REVIEW.html`. Approve/revise (`ovs.py revise` / `--approve`), then pass `--plan` to `ovs.py blueprint` (Expert HyperFrames mode) or `ovs.py produce` (fast rough-cut mode).
- **Direct visual QA:** Inspect generated `STORYBOARD_FRAMES.jpg`, `*_QA_SHEET.jpg`, and `CINE_SCORE_OVERLAY.png` before claiming completion.
- **Privacy & hygiene:** Never commit `clients/`, binaries, or API keys — always run `python ovs.py hygiene` before committing.
- **Folder layout:** Keep domain code modular (`src/core`, `src/planning`, `src/qc`, `src/audio`, `src/graphics`, `src/media`, `src/ads`, `src/agency`).

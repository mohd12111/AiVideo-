# CLAUDE.md — Open Video Studio

This repository's single source of truth is [AGENTS.md](AGENTS.md). Follow all rules there first.

## Quick Orientation for Claude Code
- **Primary CLI:** Always run `python ovs.py <command>` (zero in-browser editor, zero installer scripts).
- **Skills Index (88 skills):** Read [.agents/skills/SKILLS_INDEX.md](.agents/skills/SKILLS_INDEX.md) and start with [.agents/skills/open-video-studio/SKILL.md](.agents/skills/open-video-studio/SKILL.md) (plus `.agents/skills/video-editing-router/SKILL.md` for routing). Editable HyperFrames registry modules (213 blocks, 239 components, 9 examples, 4 themes) live under [assets/templates/hyperframes-registry/](assets/templates/hyperframes-registry/).
- **Plan-First & Visual QA:**
  1. `python ovs.py plan --video "<raw.mp4>" --prompt "<direction>"` → review `PRE_EDIT_PLAN.md`, `STORYBOARD.md`, `STORYBOARD_FRAMES.jpg`.
  2. Use `python ovs.py shot-render --first-shot-sample` (or `studio-render`) to get sign-off on the hero shot before rendering the full sequence.
  3. Always inspect rendered `*_QA_SHEET.jpg` images before claiming completion.
- **Commercial Safety & Hygiene:**
  - Keep all tracked files universal and product-agnostic (zero client names/logos/secrets).
  - Never copy code from noncommercial third-party repositories (see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)).
  - Run `python ovs.py hygiene` and `python ovs.py test` before committing or pushing.
- **Key Workflow Commands Added in `v8.7+`:**
  - `python ovs.py shots list|show|render` — 24 curated Apache-2.0-inspired HTML/SVG/GSAP shot recipes + 8 domain theme frames
  - `python ovs.py web-capture --url <url> --out <out.mp4>` — Playwright smooth scroll/zoom "film the page" capture
  - `python ovs.py shot-render` — content-hashed per-shot cache, `--only <id>`, `--first-shot-sample`, and `--alpha-shot <id>` transparent overlay export
  - `python ovs.py voice-trim --audio <in> --out <out>` — script-grounded pause/silence trimmer with frame-aligned EDL JSON

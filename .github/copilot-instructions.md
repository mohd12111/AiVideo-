# VS Code Copilot Instructions — Open Video Studio (`v8.0.0`)

Follow [AGENTS.md](../AGENTS.md) and [.agents/skills/open-video-studio/SKILL.md](../.agents/skills/open-video-studio/SKILL.md) as the single source of truth.

Key rules:
- **Zero browser UI & zero install scripts:** Do not recreate `src/studio/`, `.bat`, or `.sh` installers. When asked to *"install it"*, follow the checklist in `AGENTS.md` directly. Run everything through `python ovs.py <command>`.
- **Primary command:** `python ovs.py produce --video "<path>" --prompt "<direction>" --mode preview|final` (auto-versions `v1 -> v2 -> v3`, Dynamic Auto Multi-Mix, spatial captions, QA contact sheet).
- **Direct visual QA:** Inspect generated `*_QA_SHEET.jpg` and `CINE_SCORE_OVERLAY.png` before claiming completion.
- **Privacy & hygiene:** Never commit `clients/`, binaries, or API keys — always run `python ovs.py hygiene` before committing.
- **AI connection:** Recommend connecting an AI agent (Antigravity / VS Code Copilot) or local free API keys in gitignored `clients/.ovs_ai_config.json` for best script, B-roll, and QA quality.

# Third-Party Notices & License Boundaries

Open Video Studio keeps commercial client-work safety strict. Only permissively licensed inspirations/skills are incorporated here; noncommercial and AGPL-3.0 external apps are **never vendored**.

## 1. Curated Skills & References (`.agents/skills/` & `assets/templates/hyperframes-registry/`)
See [.agents/skills/SKILLS_INDEX.md](.agents/skills/SKILLS_INDEX.md) for the complete 88-skill list and upstream attributions:
- `open-video-studio`: `mohd12111/AiVideo-`
- `ai-film-director`: Adapted from `smixs/visual-skills` (`CC-BY-4.0`, Serge Shima)
- `remotion-motion-graphics`: `haidrrrry/claude-remotion-skill` (`MIT`)
- `remotion-markup`: `remotion-dev/skills` (Official Remotion Agent Skills)
- 20 editing/2D/3D/audio workflow skills: `iamaanahmad/agents-video-editing-skills`
- 8 custom human-editor, color, transitions, content-playbook & viral strategy skills authored for Open Video Studio.
- 16 HyperFrames skills + `assets/templates/hyperframes-registry/` (213 blocks, 239 components, 9 examples, 4 themes, `Apache-2.0`): `heygen-com/hyperframes` (per-asset third-party notices preserved inside each module folder; `.hdr`/`.glb` excluded for repo hygiene).
- 10 OpenFilm skills (`MIT`): `openfilm/openfilm`
- `video-shotcraft` (`Apache-2.0`, `.agents/skills/video-shotcraft/LICENSE` included): `Vincentwei1021/video-shotcraft`
- 10 iArt Motion Skills: `iart-ai/motion-skills`
- `motion-video-director` (1 comprehensive playbook)
- 18 Three.js 3D skills (`threejs-*`)

## 2. Permissive Shot-Recipe & Workflow References (`Apache-2.0`)
- **`Vincentwei1021/video-shotcraft`** (`https://github.com/Vincentwei1021/video-shotcraft`, **`Apache-2.0`**):
  - Open Video Studio's HTML/CSS/SVG/GSAP shot-recipe taxonomy (`src/graphics/shot_recipes.py`, `assets/templates/shot_recipes.json`) and Playwright real-page filming pattern (`src/media/web_capture.py`) adapt high-level categories (`opening`, `camera`, `typography`, `ui-entrance`, `interaction`, `data`, `effects`, `rhythm`, `transition`, `outro`) into standalone zero-Node Python/Playwright/FFmpeg implementations.
- **Optional Vision, Depth & Transitions Ecosystem (`BSD-3-Clause` / `Apache-2.0` / `MIT`):**
  - `Breakthrough/PySceneDetect` (`BSD-3-Clause`) — optional shot-cut detection (`requirements-vision.txt`).
  - `DepthAnything/Depth-Anything-V2` (`Apache-2.0`) — optional monocular depth backend referenced by `src/media/depth_focus.py`.
  - `google-ai-edge/mediapipe` (`Apache-2.0`) — optional Face Mesh / gaze landmark backend (`requirements-vision.txt`).
  - `bryanwhl/ffmpeg-video-editor` (`MIT`) — FFmpeg `xfade` transition catalog reference (`.agents/skills/ffmpeg-transitions-pack/SKILL.md`, `src/core/creative_presets.py`).

## 3. Clean-Room Concepts Only (NO Code Copied)
- **`Vincentwei1021/video-talkcraft`** (`https://github.com/Vincentwei1021/video-talkcraft`):
  - Licensed under a **noncommercial** license. **Zero source code, templates, or recipe cards from `video-talkcraft` are copied into this repository.**
  - Features such as per-shot cached rendering (`src/core/shot_renderer.py`), first-shot sample approval, script-grounded pause/voice pre-trimming (`src/audio/voice_trim.py`), and domain theme frames are **100% original clean-room implementations** authored for Open Video Studio.

## 4. Standalone External Companions (Not Vendored)
These projects are **`AGPL-3.0`** / proprietary and must be run separately outside this repository (see [docs/INSTALL.md](docs/INSTALL.md)):
- **`anthropics/claude-code`** — External terminal AI coding agent CLI.
- **`debpalash/VoiceStudio`** (`AGPL-3.0`) — Local voice cloning/TTS/dubbing app.
- **`OpenMontageInc/OpenMontage`** (`AGPL-3.0`) — External agentic video production system.

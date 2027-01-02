# Open Video Studio — Complete 92-Skill Pack

All **92 skills** live under `.agents/skills/<skill-name>/` (each containing `SKILL.md`), alongside the editable HyperFrames registry source modules under `assets/templates/hyperframes-registry/` (**213 blocks**, **239 components**, **9 examples**, **4 theme files**, `registry.json`, and `gemini-extension.json`).

## Core Open Video Studio & Editing Pack (36 Core Skills)

- `ai-film-director`
- `audio-mixing`
- `blender-video-production`
- `broll-visual-storytelling`
- `captions-subtitles`
- `cinema-understanding`
- `cinematic-color-film-look`
- `conversion-creative-director`
- `demucs-stem-separation`
- `expert-editor-judgment`
- `ffmpeg-essentials`
- `ffmpeg-transitions-pack`
- `human-video-director`
- `hyperframes-html-video`
- `lighting-relight-depth`
- `manim-technical-animation`
- `motion-canvas-video`
- `motion-design-craft`
- `moviepy-python-video`
- `open-video-studio`
- `platform-export`
- `rembg-background-cutouts`
- `remotion-markup`
- `remotion-motion-graphics`
- `screen-recording-demos`
- `sound-design-foley-craft`
- `threejs-video-scenes`
- `thumbnails`
- `transitions-2d-3d-animation`
- `vertical-shorts`
- `video-content-playbooks`
- `video-editing-router`
- `video-planning`
- `video-qa`
- `viral-video-strategy`
- `voiceover-tts`

## Ultimate Mega Skills Pack (56 Added Skills)

### HyperFrames by HeyGen (16 Skills — Apache-2.0)
- `agent-wrapped`
- `captions-overlay`
- `changelog-video`
- `cut-the-curve`
- `figma`
- `hyperframes`
- `hyperframes-cli`
- `hyperframes-registry`
- `media-use`
- `motion-doctrine`
- `oversized-cursor`
- `remotion-to-hyperframes`
- `reverse-any-video`
- `seam-craft`
- `slideshow`
- `style-sampling`

Registry source modules: `assets/templates/hyperframes-registry/` (`blocks/`, `components/`, `examples/`, `themes/`, `registry.json`, `gemini-extension.json`).

### OpenFilm (10 Skills — MIT)
- `openfilm`
- `openfilm-after-effects`
- `openfilm-canvas`
- `openfilm-capcut`
- `openfilm-cut`
- `openfilm-davinci-resolve`
- `openfilm-film`
- `openfilm-media`
- `openfilm-premiere-pro`
- `openfilm-sound`

### Product Promo Shotcraft (1 Skill — Apache-2.0)
- `video-shotcraft`

### iArt Motion Skills (10 Skills)
- `animated-infographic`
- `animation-principles`
- `chart-animation`
- `explainer-video`
- `javascript-animation`
- `lower-thirds`
- `motion-art-direction`
- `remotion-video`
- `repo-launch-video`
- `talking-head-b-roll`

### Motion Video Director (1 Skill)
- `motion-video-director`

### Three.js 3D Skills (18 Skills)
- `threejs-animation`
- `threejs-asset-pipeline`
- `threejs-audio`
- `threejs-exporters`
- `threejs-fundamentals`
- `threejs-geometry`
- `threejs-interaction`
- `threejs-labels`
- `threejs-lighting`
- `threejs-loaders`
- `threejs-materials`
- `threejs-performance`
- `threejs-physics`
- `threejs-postprocessing`
- `threejs-react-three-fiber`
- `threejs-shaders`
- `threejs-textures`
- `threejs-webxr`

## Hygiene Exclusions (Repo Policy)

Per `tests/check_repo_hygiene.py`, the following 9 binary/oversized files from `AiVideo_Ultimate_Mega_Skills_Pack.zip` (plus the 3 root installer files per zero-installer-scripts policy) were intentionally excluded:
- `.agents/skills/agent-wrapped/assets/claude/foley.m4a` (`.m4a` forbidden)
- `.agents/skills/video-shotcraft/template/public/textures/live/detail-experiments.png` (3.26 MB > 2 MB limit)
- `assets/templates/hyperframes-registry/blocks/glass-shard-title/assets/ferndale_studio_01_1k.hdr` (`.hdr` forbidden)
- `assets/templates/hyperframes-registry/blocks/ios26-liquid-glass/models/{iphone,macbook}.glb` (`.glb` forbidden / oversized)
- `assets/templates/hyperframes-registry/blocks/macos-tahoe-liquid-glass/models/{iphone,macbook}.glb` (`.glb` forbidden / oversized)
- `assets/templates/hyperframes-registry/blocks/vfx-iphone-device/models/{iphone,macbook}.glb` (`.glb` forbidden / oversized)

## Upstream Attributions

- `open-video-studio`: `mohd12111/AiVideo-`
- `ai-film-director`: Adapted from `smixs/visual-skills` (CC-BY-4.0, Serge Shima)
- `remotion-motion-graphics`: `haidrrrry/claude-remotion-skill` (MIT)
- `remotion-markup`: `remotion-dev/skills` (Official Remotion Agent Skills)
- 20 workflow/editing/2D/3D/audio skills: `iamaanahmad/agents-video-editing-skills`
- 8 custom human-editor, color, transitions, content-playbook, and viral strategy skills authored for Open Video Studio.
- HyperFrames skills & registry modules: `heygen-com/hyperframes` (Apache-2.0)
- OpenFilm skills: `openfilm/openfilm` (MIT)
- `video-shotcraft`: `Vincentwei1021/video-shotcraft` (Apache-2.0)
- iArt Motion Skills: `iart-ai/motion-skills`
- `motion-video-director` & Three.js 3D skills (`threejs-*`): included from `AiVideo_Ultimate_Mega_Skills_Pack.zip`.

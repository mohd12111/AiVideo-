---
name: agentic-video-orchestrator
description: Master routing playbook and human-craft rules for combining ALL installed repos, tools, plugins, assets, and skills in Open Video Studio (ovs.py, HyperFrames, GSAP, Blender 5.3, Earshot, illustrate, rea-video, video-use, Manim, lemo-opuscar, lighting/depth, conversion goals). Read BEFORE planning, editing, scoring, or rendering any video.
---

# Agentic Video Orchestrator — Master Routing & Human-Craft Rules

Use **the right specialized tool for each beat** instead of forcing one template across a whole video. Always stay **100% local, free-only, commercial-safe, and auto-versioned** (`v1 → v2 → v3`, never overwrite).

---

## 1. Stage-by-Stage Tool Routing Matrix

| Stage | Primary Tool / Skill | When to Trigger |
| --- | --- | --- |
| **0. Goal & Strategy** | `conversion-creative-director` (`ovs.py goal-analyze`, `ovs.py plan --goal auto\|sales\|leads\|views\|education\|trust\|event`) | **ALWAYS first** — lock primary metric, hook formula, funnel stage, and CTA hold before styling. |
| **1. Reference Analysis** | `rea-video` (`tools/rea-video`), `reverse-any-video`, `style-sampling` | When the user gives a reference video or asks *"make one like this"*. |
| **2. Rough Cut & Meaning** | `video-use`, `ovs.py cut-plan`, `ovs.py story-review`, `ovs.py blink-guard` | Retakes, false starts, filler words, uncertain transcript terms, blink-safe cuts, and J/L-cuts. |
| **3. Color, Lighting & Depth** | `lighting-relight-depth` (`lighting_fx.py`, `depth_focus.py`), `cinematic-color-film-look`, `assets/luts/` | Dynamic LUT blend (`0.45–0.65`), skin-safe CAS (`≤ 0.14`), backlit recovery, bokeh/rack-focus pulls. |
| **4. 2D Motion & Captions** | **HyperFrames + GSAP** (`gsap@3.14.2`, `assets/templates/hyperframes-registry/`), `motion-blocks`, `caption-qa`, `cut-the-curve`, `motion-doctrine` | Bespoke HTML/CSS/SVG/GSAP overlays, **ONE cohesive font family**, `CustomEase`, meaning-based highlights, typo check before render. |
| **5. Technical / Physical Cutaways** | **`illustrate`** (`.agents/skills/illustrate`) or **`video-use-manim`** / `manim-technical-animation` | Interactive 3D cutaways of machines/parts/organs (`illustrate`) or precise math/equations/graphs (`Manim`). |
| **6. Photoreal 3D Hero Assets** | **Blender 5.3** (`blender-video-production`, `assets/3d-pbr/`, `assets/hdri/`) | Studio metallic product renders, exploded assemblies, transparent `RGBA` icons (`film_transparent=True`, AgX exposure, 2K HDRI). |
| **7. Code-Generated Stylized Films** | `lemo-opuscar` *(check `LICENSE_COMMERCIAL_NOTE.md` before commercial use)* | Pure code-drawn editorial/painterly/blueprint short films when no real footage is supplied. |
| **8. Sound Design & Voice Polish** | **`earshot`** (`tools/earshot`, `real-sound`), `voice-polish`, `assets/audio/{sfx,bgm}/` | Procedural/custom 48 kHz Foley & micro-SFX (`earshot`), `adeclick` + parallel **RNNoise wet/dry `0.68–0.70`**, source-matched room tone (`-41 dBFS`), `-14 LUFS`, `-1.5 dBFS` true peak. |
| **9. Transitions** | `ffmpeg-transitions-pack`, `assets/transitions/` | **~80% clean straight cuts**; save motivated wipes/iris/sweeps for major chapter shifts. |
| **10. Visual & Delivery QA** | `hyperframes check`, `ffmpeg` contact sheets + `read_file`, `video-qa`, `ovs.py ai-tell-check` | Inspect **real rendered frames** (logo clearance, open bores, text overlaps, watermark checks) + measure `ebur128` LUFS/TP before claiming done. |

---

## 2. Hard Agentic Craft Rules (Never Break)

1. **Plan & Strategy First:** Always classify `--goal` and funnel stage before picking fonts, pacing, lighting, or CTAs. Never invent discounts, prices, stats, or part numbers.
2. **GSAP `immediateRender: false` Rule:** On ANY non-zero-start `tl.fromTo(...)` overlay (sweeps, flares, iris rings, light leaks), **ALWAYS** set `immediateRender: false` + explicit post-end `opacity: 0` so elements never freeze visible at `t=0` across logos or faces.
3. **Human Restraint Over AI Spam:**
   - **No** top progress bars by default.
   - **No** neon `#facc15` karaoke word spam or highlighting filler adverbs.
   - **No** repetitive identical whooshes on every cut (rotate SFX variants + subtle pitch/gain drift).
   - **No** `100%` RNNoise (always blend `0.65–0.75` wet/dry to keep warm human air).
   - **No** baked-in `100%` heavy LUTs or over-sharpened skin pores.
4. **Match Hero Assets Across Every Screen:** When rendering 3D product icons (`hero_*.png`) and animated 3D clips (`*_3d.mp4`), render them from the **same geometry, seal/cage type, and camera language** with `film_transparent=True` clean open bores.
5. **Inspect Real Assets Before Embedding:** Open every downloaded/bundled backdrop image (e.g., `assets/studio-stages/`), contact sheet, and zoomed crop via `read_file` to catch corner watermarks, cropped logos, overlaps, or muddy tones *before* handing off.
6. **Delivery & Versioning Discipline:**
   - Previews/drafts → **`1080p`**.
   - Finals & thumbnails → **ASK the user (`1080p` or `4K`)** and export strictly **one** matching file.
   - Auto-version every revision (`v1 → v2 → v3…`) — never overwrite previous versions.
7. **Privacy & Hygiene:** Never commit `clients/`, `tools/`, `out/`, `.wav`, `.hdr`, `.mp4`, private client brand names, or API keys to GitHub. Run `python tests/check_repo_hygiene.py` before every push.
8. **Commercial-Safe Licensing Check:** Prefer MIT / Apache-2.0 / CC0 / SIL OFL assets (`assets/fonts/`, `assets/luts/`, `assets/3d-pbr/`, `earshot`, `illustrate`, `GSAP`, `HyperFrames`). Check `LICENSE_AUDIT.md` and `lemo-opuscar/LICENSE_COMMERCIAL_NOTE.md` before commercial client delivery.

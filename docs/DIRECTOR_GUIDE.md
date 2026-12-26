# Director & Agentic Film Crew Guide (`v8.0.0`)

> [!IMPORTANT]
> **AI Connection Is Important:**
> While every local tool (`FFmpeg`, `YuNet`, `RNNoise`, `librosa`, `rembg`, `cinematography_qa.py`) runs offline with zero tokens, **connecting an AI makes a major quality difference** in script-to-scene planning, B-roll selection, Vision QA critique, and style learning.
> - **Best results:** Run inside **Antigravity** (direct visual inspection of `*_QA_SHEET.jpg` + bespoke `HyperFrames`/`Blender` graphics).
> - **Headless CLI (`python ovs.py produce`):** Configure a free **Gemini** / **NVIDIA NIM** / **Groq** / **OpenRouter `:free`** key in gitignored `clients/.ovs_ai_config.json` so the 7-Agent Self-Healing Crew uses real LLM + Vision reasoning instead of simpler local keyword fallbacks.

| Tool | Command | What It Auto-Detects & Does |
| --- | --- | --- |
| **Story Editor** | `python ovs.py story-edit <proj> --client <slug>` | Finds boring/static spans, drops duplicate takes (keeps sharpest), orders scenes (`Hook → Body → Outro`), exports `.edl` in 10 styles |
| **Prompt Director** | `python ovs.py direct "Netflix documentary"` | Maps creative requests to 6 departments: camera move, LUT, music gap, pacing, captions, SFX |
| **Auto Camera Operator** | `python ovs.py camera-op --input in.mp4 --out out.mp4` | Smooth YuNet face/multi-subject/object tracking + `16:9 → 9:16` Shorts reframe (zoom-safe!) |
| **Cinematography Score** | `python ovs.py cine-score --video in.mp4 --out-dir qa` | `0–100` score across 9 dimensions (Lighting, Exposure, Composition, Rule of Thirds, Headroom, Eye Line, Color, Focus, Shake) + overlay PNG |
| **Audio Repair Studio** | `python ovs.py audio-repair --input in.mp4 --out clean.mp4` | Auto-probes noise floor & `50/60 Hz` hum; cleans fan, AC, hum, wind, traffic, keyboard, mouth clicks (`adeclick`/`adeclip`), mild echo & loudness |
| **Silence & Filler Cut** | `python ovs.py trim-silence --input in.mp4 --out tight.mp4` | Cuts dead pauses + optional Whisper `"um/uh/aaa"` filler words |
| **Auto-Exposure Rescue** | `python ovs.py polish in.mp4 out.mp4 --fix-exposure` | Gently lifts dark/flat/overbright clips ONLY (leaves good exposure untouched) |
| **Self-Learning & Updates** | `python ovs.py learn record\|show\|updates` | Remembers approved client styles locally (`clients/<slug>/learned_style.json`) + safe read-only tool update check (`--apply` opt-in) |

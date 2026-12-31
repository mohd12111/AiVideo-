# Installation Guide (`v8.0.0` — Zero Installer Scripts, Agent-First)

> [!IMPORTANT]
> **Just open this folder in Antigravity, VS Code (Copilot), Claude Code, or Cursor and say: `"Install it"`.**
> No `.bat`, `.ps1`, or `.sh` installer scripts are shipped — your AI agent checks what you already have and installs only what is missing using the exact steps in [AGENTS.md](../AGENTS.md).

## What Your Agent Installs
1. **System check:** `python ovs.py toolchain` & `python ovs.py doctor --no-write-profile`
2. **Python `.venv` (3.10+):**
   - Core (required): `pip install -r requirements-core.txt`
   - Optional: `requirements-transcribe.txt` (Whisper), `requirements-cutout.txt` (`rembg` ONNX), `requirements-audio.txt` (`librosa`)
3. **CLI Tools (`winget` / `brew` / `apt`):**
   - Required: `ffmpeg` & `ffprobe`
   - Recommended / Optional: `auto-editor`, `imagemagick`, `inkscape`, `blender`, `yt-dlp`, `node` + `hyperframes`, `audacity`, `kdenlive`
4. **Free CC0 Local Models (`YuNet` + `RNNoise sh.rnnn`):**
   - `python ovs.py download`

## AI & Free Stock Connection (Important for Best Quality)
- **Recommended:** Edit directly inside **Antigravity** (or VS Code Copilot / Claude Code / Cursor) — the agent reads rendered `*_QA_SHEET.jpg` frames directly and writes bespoke edits.
- **Headless CLI AI keys (optional):** Saved locally in gitignored `clients/.ovs_ai_config.json` (Gemini Free, NVIDIA NIM, Groq, OpenRouter `:free`, or offline Ollama).
- **Stock videos & photos:** **Wikimedia Commons** (videos + photos), **NASA** (public-domain HD `.mp4` videos), and **Openverse** (photos + audio) work with **zero keys**. Optional modern HD/4K video key: set `COVERR_API_KEY` env var or run `python ovs.py stock set-key --provider coverr --key <KEY>`.

## Verify Your Install
```powershell
python ovs.py toolchain
python ovs.py doctor --no-write-profile
python ovs.py hygiene
```

## Optional External Companions (Standalone, Not Vendored)
These popular open-source tools are licensed under **`AGPL-3.0`** and run separately on your own machine (no source code from them is copied into this repository):
- **[VoiceStudio](https://github.com/debpalash/VoiceStudio)** — Fully-local ElevenLabs alternative (voice cloning, voice design, video dubbing, dictation, transcription & audiobooks in 646 languages, zero API keys). Ideal if you want unlimited human-grade local voiceovers (e.g., Hinglish/regional languages) on your own PC/GPU before dropping the `.mp3`/`.wav` into `clients/<client>/01_raw_uploads/`.
- **[OpenMontage](https://github.com/OpenMontageInc/OpenMontage)** — Agentic video production system (multi-pipeline scripting, stock retrieval, HyperFrames composition, reference-video analysis). Useful as an optional companion workflow alongside Open Video Studio's `ovs.py plan` & `studio-render` pipeline.


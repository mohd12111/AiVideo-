#!/usr/bin/env python3
"""
Open Video Studio v6.9.0 — Real Installed-Tools & Repos Orchestrator.
Detects every available local CLI tool & Python repo on this PC, selects the best
ones automatically for each video edit, executes them cleanly, and records exact
`tools_used[]` and `tools_skipped[]` proof!

Integrated tools:
  - RNNoise (sh.rnnn) + FFmpeg audio_repair  -> Neural voice denoise & warmth BEFORE music mix
  - auto-editor                              -> Tightens dead pauses when speech has excess silence
  - librosa                                  -> Detects exact music BPM & beat grid for rhythmic pacing
  - Inkscape                                 -> Crisp 4K vector rasterization for SVG client logos
  - rembg + onnxruntime                      -> Clean transparent cutout for attached product photos
  - ImageMagick (magick)                     -> Crisp auto-trim / sharpening polish on image cards
  - HyperFrames                              -> Pro motion graphics check when requested by prompt
  - Blender 5.3                              -> 3D element check when prompt explicitly asks for "3D"
  - PySceneDetect, faster-whisper, OpenCV YuNet, sfx_mixer, captions_builder, FFmpeg (always active!)
"""
from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
RNNOISE_MODEL = ROOT / "assets" / "models" / "sh.rnnn"
YUNET_MODEL = ROOT / "assets" / "models" / "face_detection_yunet_2023mar.onnx"
_NO_WIN = 0x08000000 if os.name == "nt" else 0


def _has_mod(mod: str) -> bool:
    try:
        __import__(mod)
        return True
    except Exception:
        return False


def _find_exe(exe: str, extra_globs: tuple[str, ...] = ()) -> str:
    """Locate CLI/GUI tools on PATH or in standard Windows install directories."""
    hit = shutil.which(exe) or (shutil.which(exe + ".cmd") if os.name == "nt" else None)
    if hit:
        return hit
    if os.name == "nt" and extra_globs:
        roots = [
            Path(os.environ.get("ProgramFiles", r"C:\Program Files")),
            Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")),
            Path(os.environ.get("LOCALAPPDATA", "")) / "Programs",
        ]
        for root in roots:
            if not root.exists():
                continue
            for pat in extra_globs:
                matches = sorted(root.glob(pat), reverse=True)
                for m in matches:
                    if m.is_file():
                        return str(m)
    return ""


def probe_toolchain() -> dict[str, Any]:
    """Return accurate live installed status of all CLI tools, Python repos & local models."""
    cli_specs = [
        ("ffmpeg", "FFmpeg", "required", "Core 4K video/audio engine, LUTs, xfade & clarity", ()),
        ("ffprobe", "FFprobe", "required", "Media resolution, FPS & codec probing", ()),
        ("auto-editor", "auto-editor", "recommended", "Auto-cuts dead pauses & silent gaps", ()),
        ("magick", "ImageMagick", "recommended", "Crisp image trim, sharpen & card prep", ("ImageMagick*/magick.exe",)),
        ("inkscape", "Inkscape", "optional", "Vector SVG logo to crisp 4K PNG", ("Inkscape/bin/inkscape.exe",)),
        ("blender", "Blender", "optional", "Real 3D hero product/badge renders (on '3D' prompts)", ("Blender Foundation/Blender*/blender.exe",)),
        ("hyperframes", "HyperFrames", "optional", "HTML/GSAP kinetic motion graphics", ()),
        ("yt-dlp", "yt-dlp", "optional", "Reference clip / audio downloader", ()),
        ("audacity", "Audacity", "optional", "GUI audio editor (headless repair uses RNNoise + FFmpeg)", (
            "Audacity*/bin/Audacity*.exe",
            "Audacity*/Audacity*.exe",
            "Audacity*/audacity.exe",
        )),
        ("kdenlive", "Kdenlive", "optional", "External desktop timeline editor (OTIO/EDL export)", (
            "Kdenlive/bin/kdenlive.exe",
            "kdenlive*/bin/kdenlive.exe",
        )),
        ("ollama", "Ollama", "optional", "Offline local LLM runtime", ("Ollama/ollama.exe",)),
    ]
    items: list[dict[str, Any]] = []
    for exe, label, tier, role, globs in cli_specs:
        found = _find_exe(exe, globs)
        items.append({"id": exe, "name": label, "kind": "cli", "tier": tier, "role": role, "installed": bool(found), "path": found})

    py_specs = [
        ("cv2", "OpenCV", "required", "Face tracking, framing, histogram scene cuts & exposure"),
        ("PIL", "Pillow", "required", "Anti-aliased glass title pills, callouts & cards"),
        ("scenedetect", "PySceneDetect", "recommended", "Automatic visual scene boundary detection"),
        ("faster_whisper", "faster-whisper", "recommended", "Offline script transcription & word timestamps"),
        ("librosa", "librosa", "recommended", "Music BPM & beat-grid detection for rhythmic cuts"),
        ("rembg", "rembg (ONNX)", "optional", "AI background cutout for product/logo images"),
        ("pysubs2", "pysubs2", "optional", "Advanced styled ASS/SRT subtitle processing"),
    ]
    for mod, label, tier, role in py_specs:
        items.append({"id": mod, "name": label, "kind": "python", "tier": tier, "role": role, "installed": _has_mod(mod), "path": ""})

    items.append({
        "id": "rnnoise", "name": "RNNoise (sh.rnnn)", "kind": "model", "tier": "recommended",
        "role": "Neural voice denoising (fan/AC/room noise)", "installed": RNNOISE_MODEL.exists(), "path": str(RNNOISE_MODEL) if RNNOISE_MODEL.exists() else "",
    })
    items.append({
        "id": "yunet", "name": "YuNet Face Model", "kind": "model", "tier": "recommended",
        "role": "Accurate face-safe framing & upper-third lock", "installed": YUNET_MODEL.exists(), "path": str(YUNET_MODEL) if YUNET_MODEL.exists() else "",
    })

    installed_n = sum(1 for x in items if x["installed"])
    return {
        "installed_count": installed_n,
        "total_count": len(items),
        "items": items,
    }


def _esc_ffmpeg_path(p: Path) -> str:
    return str(p.resolve()).replace("\\", "/").replace(":", "\\:")


def repair_voice_with_rnnoise(src_media: Path, out_wav: Path) -> tuple[bool, str]:
    """Apply real RNNoise neural denoising + speech warmth BEFORE mixing music (100% local)."""
    if not shutil.which("ffmpeg"):
        return False, "ffmpeg missing"
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    af_parts = ["aresample=48000", "highpass=f=75", "lowpass=f=15000"]
    engine = "FFmpeg afftdn"
    if RNNOISE_MODEL.exists():
        af_parts.append(f"arnndn=m='{_esc_ffmpeg_path(RNNOISE_MODEL)}':mix=0.82")
        engine = "RNNoise (sh.rnnn)"
    else:
        af_parts.append("afftdn=nf=-26")
    # Gentle vocal warmth + smooth leveling (keeps natural voice!)
    af_parts.append("equalizer=f=220:width_type=o:width=1.2:g=1.4")
    af_parts.append("equalizer=f=3400:width_type=o:width=1.4:g=1.8")
    af_parts.append("acompressor=threshold=-20dB:ratio=2.4:attack=15:release=140")
    r = subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(src_media), "-vn",
        "-af", ",".join(af_parts),
        "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2", str(out_wav),
    ], capture_output=True, text=True, timeout=90, creationflags=_NO_WIN)
    if r.returncode == 0 and out_wav.exists() and out_wav.stat().st_size > 1000:
        return True, engine
    return False, (r.stderr or "audio repair failed")[:120]


def detect_music_bpm(music_path: Path | None) -> float | None:
    """Use installed `librosa` to extract real BPM from background music."""
    if not music_path or not music_path.exists():
        return None
    try:
        import librosa
        y, sr = librosa.load(str(music_path), sr=22050, duration=45.0, mono=True)
        tempo, _ = librosa.beat.beat_track(y=y, sr=sr)
        val = float(tempo[0] if hasattr(tempo, "__len__") else tempo)
        if 40.0 <= val <= 240.0:
            return round(val, 1)
    except Exception:
        pass
    return None


def maybe_run_auto_editor(src_video: Path, out_video: Path, prompt: str = "") -> tuple[bool, str]:
    """Run installed `auto-editor` ONLY when prompt requests tight/silence-free cuts."""
    ae = shutil.which("auto-editor")
    if not ae:
        return False, "auto-editor not installed"
    pl = (prompt or "").lower()
    if not any(k in pl for k in ("remove silence", "cut pause", "cut pauses", "tight cut", "jump cut", "no silence")):
        return False, "skipped (not requested in prompt)"
    out_video.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([
        ae, str(src_video),
        "--margin", "0.18sec",
        "--silent-speed", "99999",
        "--no-open",
        "-o", str(out_video),
    ], capture_output=True, text=True, timeout=180, creationflags=_NO_WIN)
    if r.returncode == 0 and out_video.exists() and out_video.stat().st_size > 10000:
        return True, "auto-editor (silence removed)"
    return False, (r.stderr or "auto-editor skipped")[:100]


def rasterize_svg_with_inkscape(svg_path: Path, out_png: Path, width: int = 960) -> bool:
    """Use installed Inkscape to rasterize vector SVG logos sharply."""
    ink = shutil.which("inkscape")
    if not ink or not svg_path.exists():
        return False
    out_png.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([
        ink, str(svg_path), f"--export-filename={out_png}", f"--export-width={width}",
    ], capture_output=True, text=True, timeout=30, creationflags=_NO_WIN)
    return r.returncode == 0 and out_png.exists() and out_png.stat().st_size > 200


def polish_image_with_magick(src_img: Path, out_img: Path) -> bool:
    """Use installed ImageMagick to sharpen/clean client product photos before compositing."""
    mk = shutil.which("magick")
    if not mk or not src_img.exists():
        return False
    out_img.parent.mkdir(parents=True, exist_ok=True)
    r = subprocess.run([
        mk, str(src_img), "-auto-orient", "-unsharp", "0x0.75+0.6+0.02", "-strip", str(out_img),
    ], capture_output=True, text=True, timeout=20, creationflags=_NO_WIN)
    return r.returncode == 0 and out_img.exists() and out_img.stat().st_size > 200


def cutout_image_with_rembg(src_img: Path, out_png: Path) -> bool:
    """Use installed `rembg` (ONNX) to cleanly remove background on product photos."""
    try:
        from rembg import remove
        out_png.parent.mkdir(parents=True, exist_ok=True)
        raw = src_img.read_bytes()
        cut = remove(raw)
        if cut and len(cut) > 500:
            out_png.write_bytes(cut)
            return True
    except Exception:
        pass
    return False

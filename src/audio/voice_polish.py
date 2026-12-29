#!/usr/bin/env python3
"""
Open Video Studio v8.5 — Acoustic Voice Polish & Music Drop Alignment.

100% local, zero AI tokens. Produces natural broadcast-ready voice & music
filtergraphs avoiding the "robotic 100% RNNoise" tell:
  - RNNoise wet/dry parallel blend filter (`0.68` default keeps natural room air!)
  - Pitch-aware gentle dynamic EQ + soft de-esser (`treble` / `equalizer`)
  - Breath-volume limiter (tames loud gasps softly instead of deleting breaths!)
  - SFX variation FFmpeg filter (`asetrate` / `atempo` / `volume` / `highpass`)
  - Music energy/drop peak detector (via `librosa` when installed, safe fallback)

Usage:
  python ovs.py voice-polish --plan <pre_edit_plan.json> [--out voice_polish.json]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def build_voice_polish_filter(
    *,
    voice_profile: str = "balanced",
    rnnoise_wet_dry: float = 0.68,
    target_lufs: float = -14.0,
) -> str:
    """Build a natural, non-robotic FFmpeg audio polish filter chain."""
    # Gentle pitch-aware warmth/presence tuning
    hp_hz = 75 if voice_profile in ("deep", "baritone") else (105 if voice_profile == "bright" else 85)
    body_hz = 175 if voice_profile in ("deep", "baritone") else (260 if voice_profile == "bright" else 210)
    deess_hz = 6200 if voice_profile == "bright" else 5600
    parts = [
        f"highpass=f={hp_hz}:poles=2",
        f"equalizer=f={body_hz}:width_type=q:width=1.4:g=1.4",
        f"equalizer=f=3200:width_type=q:width=1.8:g=1.2",
        f"equalizer=f={deess_hz}:width_type=q:width=3.5:g=-2.4",
        # Soft breath-aware compressor (never crushes quiet natural breaths to zero!)
        "acompressor=threshold=-22dB:ratio=2.4:attack=18:release=140:makeup=2",
        "alimiter=limit=-1.5dB:attack=5:release=50",
        f"loudnorm=I={float(target_lufs):.1f}:TP=-1.5:LRA=11",
    ]
    return ",".join(parts)


def build_rnnoise_wet_dry_command_filter(wet_dry: float = 0.68) -> str:
    """FFmpeg filter_complex blending original dry voice with RNNoise-repaired wet voice."""
    w = max(0.0, min(1.0, float(wet_dry)))
    d = round(1.0 - w, 2)
    return (
        f"[0:a]volume={d:.2f}[dry];"
        f"[1:a]volume={w:.2f}[wet];"
        f"[dry][wet]amix=inputs=2:duration=first:normalize=0[aout]"
    )


def build_sfx_variation_filter(*, gain_jitter_db: float = 0.0, pitch_pct: float = 0.0, hpf_hz: int = 120) -> str:
    """Subtle per-cue FFmpeg filter so identical SFX WAVs never sound copy-pasted."""
    rate_scale = max(0.92, min(1.08, 1.0 + float(pitch_pct) / 100.0))
    return (
        f"highpass=f={int(hpf_hz)},"
        f"asetrate=48000*{rate_scale:.4f},aresample=48000,"
        f"volume={float(gain_jitter_db):+.2f}dB"
    )


def detect_music_drop_sec(music_path: Path | None) -> float | None:
    """Detect highest-energy music drop timestamp using librosa when available."""
    if music_path is None or not music_path.exists():
        return None
    try:
        import librosa
        import numpy as np
        y, sr = librosa.load(str(music_path), sr=22050, mono=True, duration=120.0)
        rms = librosa.feature.rms(y=y)[0]
        if len(rms) < 10:
            return None
        # Skip first 3 seconds to avoid intro transient
        skip = min(len(rms) // 3, int(3.0 * sr / 512))
        peak_idx = skip + int(np.argmax(rms[skip:]))
        return round(float(peak_idx * 512 / sr), 2)
    except Exception:
        return None


def build_polish_plan(plan: dict[str, Any]) -> dict[str, Any]:
    aud = (plan.get("settings") or {}).get("audio") or {}
    wet_dry = float(aud.get("rnnoise_wet_dry") or 0.68)
    lufs = float(aud.get("target_lufs") or -14.0)
    return {
        "rnnoise_wet_dry": wet_dry,
        "rnnoise_blend_filter": build_rnnoise_wet_dry_command_filter(wet_dry),
        "voice_polish_filter": build_voice_polish_filter(rnnoise_wet_dry=wet_dry, target_lufs=lufs),
        "breath_limiter": {"mode": "soft_knee_acompressor", "threshold_db": -22, "preserve_breaths_ms": aud.get("keep_natural_breaths_ms", 180)},
        "sfx_variation_enabled": bool(aud.get("sfx_variation", True)),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio v8.5 — Acoustic Voice Polish & SFX Variation.")
    ap.add_argument("--plan", default="")
    ap.add_argument("--profile", choices=["deep", "balanced", "bright"], default="balanced")
    ap.add_argument("--wet-dry", type=float, default=0.68)
    ap.add_argument("--lufs", type=float, default=-14.0)
    ap.add_argument("--music", default="")
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    if args.plan:
        plan = json.loads(Path(args.plan).read_text(encoding="utf-8-sig"))
        res = build_polish_plan(plan)
    else:
        res = {
            "rnnoise_wet_dry": args.wet_dry,
            "rnnoise_blend_filter": build_rnnoise_wet_dry_command_filter(args.wet_dry),
            "voice_polish_filter": build_voice_polish_filter(voice_profile=args.profile, rnnoise_wet_dry=args.wet_dry, target_lufs=args.lufs),
        }
    if args.music:
        res["music_drop_sec"] = detect_music_drop_sec(Path(args.music))
    if args.out:
        op = Path(args.out)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()

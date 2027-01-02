#!/usr/bin/env python3
"""Open Video Studio — Lighting, Exposure Recovery & Cinema Relight Engine.

Zero-AI-token FFmpeg-native relighting presets covering studio key lift,
backlit face recovery, golden-hour rim warmth, chiaroscuro, soft halation,
and color-temperature correction.

CLI:
  python ovs.py relight --list
  python ovs.py relight --video in.mp4 --preset backlit_recovery --out out.mp4
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

LIGHTING_VF: dict[str, str] = {
    "studio_key_lift": (
        "eq=brightness=0.04:contrast=1.06:saturation=1.05:gamma=1.10,"
        "unsharp=5:5:0.35:3:3:0.0"
    ),
    "golden_rim": (
        "colorbalance=rs=0.04:gs=0.01:bs=-0.04:rh=0.09:gh=0.04:bh=-0.08,"
        "eq=contrast=1.08:saturation=1.10,vignette=PI/6"
    ),
    "moody_chiaroscuro": (
        "eq=brightness=-0.03:contrast=1.18:saturation=0.92:gamma=0.94,"
        "vignette=PI/4"
    ),
    "daylight_commercial": (
        "eq=brightness=0.02:contrast=1.07:saturation=1.08:gamma=1.03,"
        "unsharp=5:5:0.40:3:3:0.0"
    ),
    "backlit_recovery": (
        "eq=brightness=0.05:contrast=0.98:gamma=1.22:gamma_r=1.02:gamma_b=0.98,"
        "colorbalance=rs=0.03:gs=0.01:bs=-0.02"
    ),
    "night_neon": (
        "eq=brightness=-0.02:contrast=1.20:saturation=1.22:gamma=0.96,"
        "colorbalance=rs=-0.04:gs=0.02:bs=0.08:rh=0.06:bh=0.05,vignette=PI/5"
    ),
    "soft_halation": (
        "split[a][b];[b]gblur=sigma=14,eq=brightness=0.02:contrast=1.15[glow];"
        "[a][glow]blend=all_mode=screen:all_opacity=0.16,eq=contrast=1.04"
    ),
    "crisp_tech_desk": (
        "colorbalance=rs=-0.02:gs=0.01:bs=0.04,"
        "eq=contrast=1.08:saturation=1.04,unsharp=5:5:0.50:3:3:0.0"
    ),
    "doc_matte": (
        "curves=all='0/0.04 0.25/0.26 0.75/0.76 1/0.96',"
        "eq=saturation=0.90"
    ),
    "high_key_beauty": (
        "eq=brightness=0.06:contrast=1.02:saturation=1.04:gamma=1.12"
    ),
    "warm_tungsten": (
        "colorbalance=rs=0.06:gs=0.02:bs=-0.06:rm=0.03:bm=-0.03,"
        "eq=contrast=1.05:saturation=1.06"
    ),
    "cool_steel": (
        "colorbalance=rs=-0.05:gs=0.00:bs=0.07:rh=-0.03:bh=0.05,"
        "eq=contrast=1.12:saturation=0.86"
    ),
}


def build_lighting_vf(preset: str, mood: str = "") -> str:
    key = (preset or "auto").strip().lower()
    if key == "auto":
        ml = (mood or "").lower()
        if "backlit" in ml or "dark" in ml:
            key = "backlit_recovery" if "backlit" in ml else "studio_key_lift"
        elif "warm" in ml:
            key = "golden_rim"
        elif "cool" in ml:
            key = "crisp_tech_desk"
        else:
            key = "daylight_commercial"
    return LIGHTING_VF.get(key, LIGHTING_VF["daylight_commercial"])


def apply_lighting(video_path: Path, preset: str, out_path: Path, mood: str = "") -> Path:
    vf = build_lighting_vf(preset, mood=mood)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if "[glow]" in vf:
        fc = f"[0:v]{vf}[v]"
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(video_path), "-filter_complex", fc,
            "-map", "[v]", "-map", "0:a?",
            "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
            "-c:a", "copy", "-movflags", "+faststart", str(out_path),
        ]
    else:
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(video_path), "-vf", vf,
            "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p",
            "-c:a", "copy", "-movflags", "+faststart", str(out_path),
        ]
    subprocess.run(cmd, check=True)
    return out_path


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio — Lighting & Relight Engine")
    ap.add_argument("--list", action="store_true", help="List available lighting presets")
    ap.add_argument("--video", type=Path, default=None)
    ap.add_argument("--preset", default="auto")
    ap.add_argument("--mood", default="")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()

    if args.list:
        print(json.dumps({"presets": sorted(LIGHTING_VF.keys())}, indent=2))
        return
    if not args.video or not args.out:
        ap.error("--video and --out are required unless --list is set.")
    out = apply_lighting(args.video, args.preset, args.out, mood=args.mood)
    print(f"RELIGHT_OK: preset={args.preset} -> {out}")


if __name__ == "__main__":
    main()

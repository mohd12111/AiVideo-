#!/usr/bin/env python3
"""
100% Local Zero-Token Human-Grade Video Finishing Pass (FFmpeg 9.1)
Applies:
  - RNNoise neural speech denoising (sh.rnnn) — warm & natural, zero robotic gate
  - Shared 3D film LUT (neutral_film_balance.cube) — unifies mixed clips
  - Subtle organic film grain (unifies real footage + B-roll + 3D)
  - Optional two-pass vid.stab stabilization
  - Optional frameless editorial .ass subtitle burn-in
  - EBU R128 loudness normalization (-14 LUFS)

Usage:
  python scripts/local_polish.py input.mp4 output.mp4
  python scripts/local_polish.py input.mp4 output.mp4 --ass captions.ass --stabilize
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path


def resolve_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    if os.name == "nt":
        winget_root = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
        if winget_root.exists():
            matches = list(winget_root.rglob("ffmpeg.exe"))
            if matches:
                return str(matches[0])
    raise FileNotFoundError("ffmpeg not found on PATH.")


def esc_filter_path(path: Path) -> str:
    return str(path.resolve()).replace("\\", "/").replace(":", "\\:")


def main() -> int:
    parser = argparse.ArgumentParser(description="Zero-token human-grade FFmpeg finishing pass.")
    parser.add_argument("input", help="Input video file")
    parser.add_argument("output", help="Output video file")
    parser.add_argument("--ass", help="Optional .ass subtitle file for frameless burn-in")
    parser.add_argument("--lut", help="Optional custom .cube LUT (defaults to neutral_film_balance.cube)")
    parser.add_argument("--stabilize", action="store_true", help="Run two-pass vid.stab stabilization")
    parser.add_argument("--no-rnnoise", action="store_true", help="Use mild afftdn instead of RNNoise")
    parser.add_argument("--grain", type=int, default=0, help="Optional subtle film grain 0..6 (default: 0 for crisp zero-blur output)")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[2]
    ffmpeg = resolve_ffmpeg()
    src = Path(args.input).resolve()
    dst = Path(args.output).resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)

    _lut_new = root / "assets" / "luts" / "neutral_film_balance.cube"
    _rnn_new = root / "assets" / "models" / "sh.rnnn"
    lut_path = Path(args.lut).resolve() if args.lut else (_lut_new if _lut_new.exists() else root / "04_assets_and_elements" / "graphics_and_logos" / "neutral_film_balance.cube")
    rnn_path = _rnn_new if _rnn_new.exists() else root / "04_assets_and_elements" / "models" / "sh.rnnn"

    vf_parts: list[str] = []
    trf_path: Path | None = None
    if args.stabilize:
        trf_path = dst.parent / f".{dst.stem}.trf"
        print("Pass 1/2: analyzing camera shake (vid.stab)...")
        subprocess.run(
            [ffmpeg, "-y", "-hide_banner", "-i", str(src), "-vf", f"vidstabdetect=shakiness=5:accuracy=12:result='{esc_filter_path(trf_path)}'", "-f", "null", "-"],
            check=True,
        )
        vf_parts.append(f"vidstabtransform=input='{esc_filter_path(trf_path)}':smoothing=14:optzoom=1")

    if lut_path.exists():
        vf_parts.append(f"lut3d=file='{esc_filter_path(lut_path)}':interp=tetrahedral")
    if args.grain > 0:
        vf_parts.append(f"noise=alls={min(6, args.grain)}:allf=t+u")
    if args.ass and Path(args.ass).exists():
        vf_parts.append(f"ass=filename='{esc_filter_path(Path(args.ass))}'")
    vf_parts.append("format=yuv420p")

    af_parts = ["aresample=48000", "highpass=f=70"]
    if not args.no_rnnoise and rnn_path.exists():
        af_parts.append(f"arnndn=m='{esc_filter_path(rnn_path)}'")
    else:
        af_parts.append("afftdn=nf=-28")
    af_parts.append("loudnorm=I=-14:TP=-1.5:LRA=11")

    print(f"Rendering human-grade polished video -> {dst.name}...")
    subprocess.run(
        [
            ffmpeg, "-y", "-hide_banner", "-i", str(src),
            "-vf", ",".join(vf_parts),
            "-af", ",".join(af_parts),
            "-c:v", "libx264", "-profile:v", "high", "-preset", "slow", "-crf", "14",
            "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
            "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
            "-movflags", "+faststart",
            str(dst),
        ],
        check=True,
    )
    if trf_path and trf_path.exists():
        trf_path.unlink(missing_ok=True)
    print(f"Done: {dst}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

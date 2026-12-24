#!/usr/bin/env python3
"""
Optical-Flow Style Speed Ramp Builder (zero AI tokens, FFmpeg CPU-native).
Creates smooth trailer-grade fast -> slow-mo -> fast segments (or clean constant slow-mo)
with zero choppy frame skips.

Usage:
  python ovs.py speed-ramp --input clip.mp4 --out ramped.mp4 --slow-factor 2.0 --fps 30
  python ovs.py speed-ramp --input clip.mp4 --out ramped.mp4 --ramp-mode hero_pulse
"""
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path


def speed_ramp(src: Path, out: Path, slow_factor: float = 1.6, fps: int = 30, mode: str = "smooth_slow") -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    slow_factor = max(0.5, min(4.0, float(slow_factor)))
    if mode == "hero_pulse":
        # Gentle smooth ramp: brisk intro -> calm hero middle -> brisk exit
        expr = f"setpts='PTS*(1.0+{slow_factor - 1.0:.2f}*pow(sin(PI*min(T/4.0,1.0)),2))'"
        vf = f"{expr},framerate=fps={fps}:interp_start=0:interp_end=255:scene=100"
    else:
        vf = f"setpts={slow_factor:.4f}*PTS,framerate=fps={fps}:interp_start=0:interp_end=255:scene=100"

    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(src), "-vf", vf, "-an",
        "-g", "15", "-c:v", "libx264", "-preset", "fast", "-crf", "16",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out),
    ], check=True)
    print(f"SPEED_RAMP_OK ({mode}, {slow_factor}x): {out} ({out.stat().st_size:,} bytes)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--slow-factor", type=float, default=1.6)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--ramp-mode", default="smooth_slow", choices=["smooth_slow", "hero_pulse"])
    args = ap.parse_args()
    speed_ramp(Path(args.input), Path(args.out), args.slow_factor, args.fps, args.ramp_mode)


if __name__ == "__main__":
    main()

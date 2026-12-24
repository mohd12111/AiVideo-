#!/usr/bin/env python3
"""
Physical Cinema Transitions Joiner (zero AI tokens, FFmpeg native).
Joins two clips with real optical transitions instead of flat hard cuts:
  whip_left | whip_right | dissolve | luma_fade | zoom_in | iris_circle

Usage:
  python ovs.py transition --a clip1.mp4 --b clip2.mp4 --type whip_left --duration 0.45 --out joined.mp4
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

XFADE_MAP = {
    "whip_left":   "smoothleft",
    "whip_right":  "smoothright",
    "dissolve":    "fade",
    "luma_fade":   "fadeblack",
    "zoom_in":     "zoomin",
    "iris_circle": "circleopen",
    "film_burn":   "fadewhite",
}


def _dur(p: Path) -> float:
    r = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "json", str(p)
    ], capture_output=True, text=True, check=True)
    return float(json.loads(r.stdout)["format"]["duration"])


def join_transition(clip_a: Path, clip_b: Path, out: Path, tx_type: str = "whip_left", tx_dur: float = 0.40) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    dur_a = _dur(clip_a)
    tx_dur = max(0.15, min(1.5, min(tx_dur, dur_a * 0.45)))
    offset = max(0.05, dur_a - tx_dur)
    xf = XFADE_MAP.get(tx_type, "fade")

    fc = (
        f"[0:v]fps=30,format=yuv420p[va];"
        f"[1:v]fps=30,format=yuv420p[vb];"
        f"[va][vb]xfade=transition={xf}:duration={tx_dur:.3f}:offset={offset:.3f}[vout]"
    )
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(clip_a), "-i", str(clip_b),
        "-filter_complex", fc, "-map", "[vout]", "-an",
        "-c:v", "libx264", "-preset", "fast", "-crf", "16",
        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out),
    ], check=True)
    print(f"TRANSITION_OK ({tx_type}->{xf}, {tx_dur:.2f}s): {out}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--a", required=True)
    ap.add_argument("--b", required=True)
    ap.add_argument("--type", default="whip_left", choices=list(XFADE_MAP.keys()))
    ap.add_argument("--duration", type=float, default=0.40)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    join_transition(Path(args.a), Path(args.b), Path(args.out), args.type, args.duration)


if __name__ == "__main__":
    main()

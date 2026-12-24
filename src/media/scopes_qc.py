#!/usr/bin/env python3
"""
Broadcast Color Scopes Generator (zero AI tokens, FFmpeg native).
Renders a single proof image combining:
  - Input frame
  - Luma Waveform (exposure & highlight clipping check)
  - Vectorscope (skin-tone line & saturation check)
  - RGB Parade (white balance & color cast check)

Usage:
  python ovs.py scopes --input video.mp4 --at 2.0 --out scopes.png
"""
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path


def generate_scopes(video_path: Path, out_png: Path, at_sec: float = 1.0) -> None:
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fc = (
        "[0:v]scale=480:360:force_original_aspect_ratio=decrease,pad=480:360:(ow-iw)/2:(oh-ih)/2,split=4[img][w][v][p];"
        "[w]waveform=mode=column:display=overlay:scale=ire,scale=480:360,format=rgb24[wf];"
        "[v]format=yuv444p,vectorscope=mode=color2:graticule=green,scale=480:360,format=rgb24[vs];"
        "[p]waveform=mode=column:components=7:display=parade,scale=480:360,format=rgb24[rp];"
        "[img]format=rgb24[im];"
        "[im][wf][vs][rp]xstack=inputs=4:layout=0_0|w0_0|0_h0|w0_h0[out]"
    )
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-ss", f"{at_sec:.2f}", "-i", str(video_path),
        "-filter_complex", fc, "-map", "[out]", "-frames:v", "1", str(out_png),
    ], check=True)
    print(f"SCOPES_OK: {out_png} ({out_png.stat().st_size:,} bytes)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--at", type=float, default=1.0)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    generate_scopes(Path(args.input), Path(args.out), args.at)


if __name__ == "__main__":
    main()

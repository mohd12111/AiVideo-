#!/usr/bin/env python3
"""
Fast 720p Hardware-Accelerated Edit Proxy Generator (zero AI tokens).
Turns heavy 4K client raw footage into snappy 720p editing proxies using
Intel QSV / NVIDIA NVENC / Apple VideoToolbox (or libx264 veryfast fallback)
so long edits scrub effortlessly even on laptops! Final exports still use original 4K.

Usage:
  python ovs.py proxy --input raw_4k.mp4 --out proxy_720p.mp4
"""
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path


def _pick_fast_enc() -> tuple[str, list[str]]:
    for enc, args in [
        ("h264_nvenc",        ["-c:v", "h264_nvenc", "-preset", "p2", "-cq", "24", "-pix_fmt", "yuv420p"]),
        ("h264_videotoolbox", ["-c:v", "h264_videotoolbox", "-q:v", "55", "-pix_fmt", "yuv420p"]),
        ("h264_qsv",          ["-c:v", "h264_qsv", "-global_quality", "24", "-pix_fmt", "nv12"]),
    ]:
        try:
            r = subprocess.run([
                "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", "testsrc=size=320x180:rate=30:duration=0.2", "-c:v", enc, "-f", "null", "-",
            ], capture_output=True, timeout=8)
            if r.returncode == 0:
                return enc, args
        except Exception:
            pass
    return "libx264", ["-c:v", "libx264", "-preset", "ultrafast", "-crf", "24", "-pix_fmt", "yuv420p"]


def make_proxy(src: Path, out: Path, max_dim: int = 720) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    enc_name, enc_args = _pick_fast_enc()
    vf = f"scale='if(gt(iw,ih),-2,{max_dim})':'if(gt(iw,ih),{max_dim},-2)'"
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(src), "-vf", vf, "-g", "15",
        *enc_args, "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-movflags", "+faststart", str(out),
    ], check=True)
    print(f"PROXY_OK ({enc_name}): {out} ({out.stat().st_size:,} bytes)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--size", type=int, default=720)
    args = ap.parse_args()
    make_proxy(Path(args.input), Path(args.out), args.size)


if __name__ == "__main__":
    main()

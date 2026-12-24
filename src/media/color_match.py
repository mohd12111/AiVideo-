#!/usr/bin/env python3
"""
Automatic shot-to-shot color & exposure matching (zero AI tokens, OpenCV LAB transfer).
Matches any clip's tone, white balance, and contrast floor to a chosen reference clip
so Clip 1, Clip 2, and Clip 3 look like they were filmed with the same camera & lighting.

Usage:
  python ovs.py color-match --ref clip1.mp4 --src clip2.mp4 --out clip2_matched.mp4 --strength 0.75
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np


def _sample_lab_stats(video_path: Path, samples: int = 8) -> tuple[np.ndarray, np.ndarray]:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {video_path}")
    total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
    step = max(1, total // max(1, samples))
    pixels = []
    for idx in range(0, total, step):
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok:
            continue
        small = cv2.resize(frame, (160, 160))
        lab = cv2.cvtColor(small, cv2.COLOR_BGR2LAB).astype(np.float32)
        pixels.append(lab.reshape(-1, 3))
    cap.release()
    arr = np.concatenate(pixels, axis=0)
    return arr.mean(axis=0), np.maximum(arr.std(axis=0), 1e-3)


def match_color(ref_video: Path, src_video: Path, out_video: Path, strength: float = 0.75) -> dict:
    ref_m, ref_s = _sample_lab_stats(ref_video)
    src_m, src_s = _sample_lab_stats(src_video)

    # Convert LAB mean/std differences into safe FFmpeg eq + colorbalance parameters
    l_shift = float(np.clip((ref_m[0] - src_m[0]) / 255.0 * strength, -0.18, 0.18))
    l_ratio = float(np.clip(1.0 + (ref_s[0] / src_s[0] - 1.0) * 0.55 * strength, 0.78, 1.28))
    a_shift = float(np.clip((ref_m[1] - src_m[1]) / 128.0 * 0.45 * strength, -0.18, 0.18))
    b_shift = float(np.clip((ref_m[2] - src_m[2]) / 128.0 * 0.45 * strength, -0.18, 0.18))

    vf = (
        f"eq=brightness={l_shift:.4f}:contrast={l_ratio:.4f},"
        f"colorbalance=rm={a_shift:.4f}:gm={-a_shift*0.5:.4f}:bm={-b_shift:.4f}"
    )
    out_video.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(src_video), "-vf", vf,
        "-c:v", "libx264", "-preset", "fast", "-crf", "10", "-bf", "0", "-g", "15",
        "-pix_fmt", "yuv420p", "-c:a", "copy",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-movflags", "+faststart", str(out_video),
    ], check=True)
    stats = {
        "ref": str(ref_video), "src": str(src_video), "out": str(out_video),
        "strength": strength, "brightness": round(l_shift, 4),
        "contrast": round(l_ratio, 4), "a_shift": round(a_shift, 4), "b_shift": round(b_shift, 4),
    }
    print(f"COLOR_MATCH_OK: {json.dumps(stats)}")
    return stats


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", required=True)
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--strength", type=float, default=0.75)
    args = ap.parse_args()
    match_color(Path(args.ref), Path(args.src), Path(args.out), args.strength)


if __name__ == "__main__":
    main()

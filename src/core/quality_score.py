#!/usr/bin/env python3
"""
Objective Perceptual Video Quality Scorer (zero AI tokens, FFmpeg native).
Computes SSIM, PSNR, and VMAF (when libvmaf is available) comparing a reference video
against an exported/compressed master so quality claims are mathematically verified.

Usage:
  python ovs.py vmaf --ref source.mp4 --dist exported_master.mp4
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path


def score_quality(ref: Path, dist: Path, use_vmaf: bool = True) -> dict:
    # Align resolution & FPS cleanly before comparing
    fc_ssim = "[0:v]scale=1280:-2[r];[1:v][r]scale2ref=flags=bicubic[d][r2];[d][r2]ssim;[d][r2]psnr"
    r = subprocess.run([
        "ffmpeg", "-hide_banner", "-i", str(ref), "-i", str(dist),
        "-filter_complex",
        "[0:v]setpts=PTS-STARTPTS,split=2[r1][r2];[1:v]setpts=PTS-STARTPTS,split=2[d1][d2];"
        "[d1][r1]scale2ref=flags=bicubic[ds][rs];[ds][rs]ssim;[d2][r2]scale2ref=flags=bicubic[dp][rp];[dp][rp]psnr",
        "-f", "null", "-",
    ], capture_output=True, text=True)
    txt = r.stderr
    ssim_m = re.findall(r"All:([\d.]+)", txt)
    psnr_m = re.findall(r"average:([\d.]+|inf)", txt)
    out = {
        "ref": str(ref), "dist": str(dist),
        "ssim": float(ssim_m[-1]) if ssim_m else None,
        "psnr_db": psnr_m[-1] if psnr_m else None,
        "vmaf": None,
    }
    if use_vmaf:
        rv = subprocess.run([
            "ffmpeg", "-hide_banner", "-i", str(dist), "-i", str(ref),
            "-lavfi", "[0:v][1:v]scale2ref=flags=bicubic[d][r];[d][r]libvmaf=log_fmt=json",
            "-f", "null", "-",
        ], capture_output=True, text=True)
        vm = re.findall(r"VMAF score:\s*([\d.]+)", rv.stderr)
        if vm:
            out["vmaf"] = float(vm[-1])
    print(f"QUALITY_SCORE_OK: {json.dumps(out)}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", required=True)
    ap.add_argument("--dist", required=True)
    ap.add_argument("--no-vmaf", action="store_true")
    args = ap.parse_args()
    score_quality(Path(args.ref), Path(args.dist), not args.no_vmaf)


if __name__ == "__main__":
    main()

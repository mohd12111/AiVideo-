#!/usr/bin/env python3
"""
Pre-Edit Source Quality Gate (zero AI tokens, FFprobe + OpenCV).
Inspects ANY client video BEFORE editing so low-res WhatsApp clips or low-bitrate
sources are caught immediately instead of getting silently stretched into blurry 4K!

Usage:
  python ovs.py audit-source input.mp4
  python ovs.py audit-source input.mp4 --target-res 4k --target-fps 60
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

MIN_BITRATE_MBPS = {
    480: 1.5,
    720: 3.5,
    1080: 6.5,
    2160: 20.0,
}


def _sharpness(video: Path, samples: int = 8) -> float:
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        return 0.0
    total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
    step = max(1, total // max(1, samples))
    vals = []
    for i in range(0, total, step):
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)
        ok, frame = cap.read()
        if not ok:
            continue
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        vals.append(float(cv2.Laplacian(gray, cv2.CV_64F).var()))
    cap.release()
    return round(float(np.median(vals)), 1) if vals else 0.0


def audit_source(video: Path, target_res: str = "native", target_fps: int | None = None) -> dict:
    r = subprocess.run([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate,bit_rate,codec_name,pix_fmt",
        "-show_entries", "format=bit_rate,duration",
        "-of", "json", str(video),
    ], capture_output=True, text=True, check=True)
    info = json.loads(r.stdout)
    st = info["streams"][0]
    w, h = int(st["width"]), int(st["height"])
    short_edge = min(w, h)
    num, den = (st.get("r_frame_rate", "30/1") + "/1").split("/")[:2]
    fps = round(float(num) / max(1.0, float(den)), 2)
    br_raw = st.get("bit_rate") or info.get("format", {}).get("bit_rate") or 0
    mbps = round(int(br_raw) / 1_000_000.0, 2)
    sharp = _sharpness(video)

    warnings: list[str] = []
    if short_edge < 720:
        warnings.append(f"LOW_RES_SOURCE ({w}x{h}): Ask client for the original camera file (not WhatsApp video!) or use AI upscaling.")
    elif short_edge < 1080:
        warnings.append(f"SUB_1080P ({w}x{h}): Avoid linear 4K upscale — keep export at native/1080p or use Real-ESRGAN.")

    if target_res in ("4k", "2160p") and short_edge < 1440:
        warnings.append(f"UPSCALE_RISK: Exporting {w}x{h} to 4K requires {round(2160/max(1,short_edge),1)}x linear stretch — edges will soften!")

    floor = 20.0 if short_edge >= 2160 else (6.5 if short_edge >= 1080 else (3.5 if short_edge >= 720 else 1.5))
    if mbps > 0 and mbps < floor:
        warnings.append(f"LOW_BITRATE ({mbps} Mbps < {floor} Mbps): Source is heavily compressed.")

    if target_fps and fps >= 50 and target_fps <= 30:
        warnings.append(f"FPS_DROP: Source is {fps} fps; exporting at {target_fps} fps discards half the motion smoothness.")

    if sharp < 35.0:
        warnings.append(f"SOFT_FOCUS (sharpness={sharp}): Source looks soft/blurry before editing.")

    status = "PASS" if not warnings else "WARN"
    res = {
        "file": str(video),
        "resolution": f"{w}x{h}",
        "short_edge": short_edge,
        "fps": fps,
        "bitrate_mbps": mbps,
        "codec": st.get("codec_name"),
        "pix_fmt": st.get("pix_fmt"),
        "sharpness_laplacian": sharp,
        "status": status,
        "warnings": warnings,
        "recommended_export": f"{'4k' if short_edge >= 2160 else ('1080p' if short_edge >= 1080 else '720p')} @ {int(round(fps))}p",
    }
    print(f"SOURCE_AUDIT_{status}: {json.dumps(res, indent=2)}")
    return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("video")
    ap.add_argument("--target-res", default="native")
    ap.add_argument("--target-fps", type=int, default=None)
    args = ap.parse_args()
    audit_source(Path(args.video), args.target_res, args.target_fps)


if __name__ == "__main__":
    main()

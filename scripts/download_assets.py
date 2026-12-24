#!/usr/bin/env python3
"""
Retry-safe CC0 model & studio HDRI downloader for Open Video Studio.
Keeps the Git repository tiny while automatically fetching verified free assets.

Assets downloaded (all public, license-verified, zero auth):
  - RNNoise sh.rnnn speech denoising model (BSD-3-Clause, GregorR/rnnoise-models)
  - OpenCV Zoo YuNet face detector ONNX (MIT)
  - Poly Haven CC0 2K studio HDRIs (studio_small_09_2k.hdr, photo_studio_loft_hall_2k.hdr)

Usage:
  python scripts/download_assets.py
  python scripts/download_assets.py --minimal   # models only (skip HDRIs)
"""
from __future__ import annotations

import argparse
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = ROOT / "04_assets_and_elements"

CORE_ASSETS = [
    {
        "name": "RNNoise speech model (sh.rnnn)",
        "url": "https://raw.githubusercontent.com/GregorR/rnnoise-models/master/somnolent-hogwash-2018-09-01/sh.rnnn",
        "dest": BASE / "models" / "sh.rnnn",
        "min_bytes": 100_000,
    },
    {
        "name": "OpenCV Zoo YuNet face detector (ONNX)",
        "url": "https://github.com/opencv/opencv_zoo/raw/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "dest": BASE / "models" / "face_detection_yunet_2023mar.onnx",
        "min_bytes": 100_000,
    },
]

HDRI_ASSETS = [
    {
        "name": "Poly Haven CC0 Studio Small 09 (2K HDRI)",
        "url": "https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/2k/studio_small_09_2k.hdr",
        "dest": BASE / "hdri" / "studio_small_09_2k.hdr",
        "min_bytes": 1_000_000,
    },
    {
        "name": "Poly Haven CC0 Photo Studio Loft Hall (2K HDRI)",
        "url": "https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/2k/photo_studio_loft_hall_2k.hdr",
        "dest": BASE / "hdri" / "photo_studio_loft_hall_2k.hdr",
        "min_bytes": 1_000_000,
    },
]


def download_one(item: dict, retries: int = 3) -> bool:
    dest: Path = item["dest"]
    if dest.exists() and dest.stat().st_size >= item["min_bytes"]:
        print(f"SKIP (already present): {item['name']} -> {dest}")
        return True
    dest.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(item["url"], headers={"User-Agent": "open-video-studio/1.0"})
            with urllib.request.urlopen(req, timeout=60) as resp:
                data = resp.read()
            if len(data) < item["min_bytes"]:
                raise RuntimeError(f"Downloaded file unexpectedly small ({len(data)} bytes)")
            dest.write_bytes(data)
            print(f"OK ({len(data):,} bytes): {item['name']}")
            return True
        except Exception as exc:
            print(f"RETRY {attempt}/{retries} failed for {item['name']}: {exc}", file=sys.stderr)
            time.sleep(2 * attempt)
    return False


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--minimal", action="store_true", help="Skip 2K studio HDRIs")
    args = ap.parse_args()
    items = CORE_ASSETS if args.minimal else (CORE_ASSETS + HDRI_ASSETS)
    ok = sum(1 for item in items if download_one(item))
    print(f"\nASSETS_READY: {ok}/{len(items)}")
    if ok != len(items):
        sys.exit(1)


if __name__ == "__main__":
    main()

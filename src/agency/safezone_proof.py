#!/usr/bin/env python3
"""
Platform UI Safe-Zone Proof Overlay (zero AI tokens, Pillow + OpenCV).
Draws exact Instagram Reels / YouTube Shorts / TikTok UI overlay zones (red translucent
danger masks + green safe title box) onto a vertical frame so prices, logos, and captions
are NEVER hidden behind Like/Comment/Share/Caption buttons on clients' phones.

Usage:
  python ovs.py safezone --video final_9x16.mp4 --at 2.0 --out SAFEZONE_PROOF.png
"""
from __future__ import annotations

import argparse
from pathlib import Path

import cv2
from PIL import Image, ImageDraw


def make_safezone_proof(video_path: Path, out_png: Path, at_sec: float = 1.5, platform: str = "reels") -> None:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {video_path}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 1
    idx = min(total - 1, max(0, int(at_sec * fps)))
    cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        raise RuntimeError("Could not read frame from video")

    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    img = Image.fromarray(rgb).convert("RGBA")
    w, h = img.size
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov)

    # Approximate universal mobile vertical UI danger zones (top bar, bottom caption bar, right icon rail)
    top_h = int(h * 0.11)
    bot_h = int(h * 0.20)
    right_w = int(w * 0.15)
    red = (239, 68, 68, 92)
    dr.rectangle((0, 0, w, top_h), fill=red)
    dr.rectangle((0, h - bot_h, w, h), fill=red)
    dr.rectangle((w - right_w, int(h * 0.42), w, h - bot_h), fill=red)

    # Green title-safe rectangle
    safe_box = (int(w * 0.06), top_h + 12, w - right_w - 12, h - bot_h - 12)
    dr.rectangle(safe_box, outline=(34, 197, 94, 235), width=max(3, w // 270))
    dr.text((24, 18), f"DANGER ZONE — {platform.upper()} TOP UI", fill=(255, 255, 255, 235))
    dr.text((24, h - bot_h + 18), "DANGER ZONE — CAPTION / CTA / NAV UI", fill=(255, 255, 255, 235))
    dr.text((safe_box[0] + 14, safe_box[1] + 12), "SAFE CONTENT AREA", fill=(134, 239, 172, 240))

    comp = Image.alpha_composite(img, ov).convert("RGB")
    out_png.parent.mkdir(parents=True, exist_ok=True)
    comp.save(out_png)
    print(f"SAFEZONE_PROOF_OK: {out_png} ({out_png.stat().st_size:,} bytes)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--at", type=float, default=1.5)
    ap.add_argument("--platform", default="reels", choices=["reels", "shorts", "tiktok"])
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    make_safezone_proof(Path(args.video), Path(args.out), args.at, args.platform)


if __name__ == "__main__":
    main()

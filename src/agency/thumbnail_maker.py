#!/usr/bin/env python3
"""
Auto-Thumbnail & Reel Cover Generator (zero AI tokens, OpenCV + Pillow).
Scans a video to pick the SHARPEST, well-exposed frame, then outputs:
  - YouTube 16:9 thumbnail (1280x720)
  - Reels/Shorts 9:16 cover (1080x1920)
with clean dark bottom gradient scrim, bold headline, and optional brand logo.

Usage:
  python ovs.py thumbnail --video final.mp4 --title "HOW IT WORKS" --out-dir thumbs --accent "#f5c96a"
"""
from __future__ import annotations

import argparse
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageOps


def _pick_best_frame(video_path: Path, samples: int = 16) -> Image.Image:
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {video_path}")
    total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
    step = max(1, total // max(1, samples))
    best_score, best_img = -1.0, None
    for i in range(step, total, step):
        cap.set(cv2.CAP_PROP_POS_FRAMES, i)
        ok, frame = cap.read()
        if not ok:
            continue
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        lum = float(gray.mean())
        exp = max(0.0, 1.0 - abs(lum - 125.0) / 130.0)
        score = sharp * (0.4 + 0.6 * exp)
        if score > best_score:
            best_score = score
            best_img = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
    cap.release()
    if best_img is None:
        raise RuntimeError("No readable frame found in video")
    return Image.fromarray(best_img)


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for p in (
        r"C:\Windows\Fonts\segoeuib.ttf",
        r"C:\Windows\Fonts\arialbd.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    ):
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _compose(frame: Image.Image, size: tuple[int, int], title: str, accent: str, logo_path: Path | None) -> Image.Image:
    w, h = size
    canvas = ImageOps.fit(frame, (w, h), method=Image.Resampling.LANCZOS).convert("RGBA")
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov)

    # Smooth bottom gradient scrim
    start_y = int(h * 0.56)
    for y in range(start_y, h):
        a = int(205 * ((y - start_y) / max(1, h - start_y)) ** 1.2)
        dr.line((0, y, w, y), fill=(10, 14, 20, a))

    font = _load_font(max(44, int(min(w, h) * 0.088)))
    txt = title.upper()
    bbox = dr.textbbox((0, 0), txt, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = (w - tw) // 2
    ty = h - th - int(h * 0.10)
    dr.text((tx + 2, ty + 3), txt, font=font, fill=(0, 0, 0, 190))
    dr.text((tx, ty), txt, font=font, fill=(248, 250, 252, 255))
    dr.rectangle((tx, ty + th + 10, tx + min(tw, int(w * 0.35)), ty + th + 16), fill=accent)

    if logo_path and logo_path.exists():
        lg = Image.open(logo_path).convert("RGBA")
        lg.thumbnail((int(w * 0.24), int(h * 0.11)), Image.Resampling.LANCZOS)
        ov.paste(lg, (int(w * 0.05), int(h * 0.05)), lg)

    return Image.alpha_composite(canvas, ov).convert("RGB")


def generate_thumbnails(video: Path, out_dir: Path, title: str, accent: str = "#f5c96a", logo: Path | None = None) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    best = _pick_best_frame(video)
    t_wide = out_dir / "THUMBNAIL_16x9.png"
    t_vert = out_dir / "COVER_9x16.png"
    _compose(best, (1280, 720), title, accent, logo).save(t_wide)
    _compose(best, (1080, 1920), title, accent, logo).save(t_vert)
    print(f"THUMBNAILS_OK: {t_wide.name}, {t_vert.name}")
    return t_wide, t_vert


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--accent", default="#f5c96a")
    ap.add_argument("--logo", default="")
    args = ap.parse_args()
    generate_thumbnails(Path(args.video), Path(args.out_dir), args.title, args.accent, Path(args.logo) if args.logo else None)


if __name__ == "__main__":
    main()

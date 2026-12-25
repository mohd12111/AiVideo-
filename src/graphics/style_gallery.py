#!/usr/bin/env python3
"""
Client Style Gallery Preview Sheet Generator (zero AI tokens, OpenCV + Pillow).
Renders ONE clean contact-sheet PNG showing ALL 8 modern caption styles + 4 sample elements
directly on top of your client's actual frame using their saved brand accent color!

Clients can pick their favorite look in 10 seconds BEFORE spending time rendering 4K.

Usage:
  python ovs.py preview-styles --video clip.mp4 --out STYLE_GALLERY.png --accent "#f5c96a"
  python ovs.py preview-styles --video clip.mp4 --client acme_cafe --out STYLE_GALLERY.png
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "core"))
from paths import CLIENTS_DIR, safe_slug  # noqa: E402

CAP_STYLES = [
    ("1. editorial_frameless", "Sharp clean quality"),
    ("2. cinema_subtitle",     "Built to last every day."),
    ("3. bold_creator",        "STOP SCROLLING"),
    ("4. karaoke_highlight",   "Watch how fast this works"),
    ("5. minimal_mono",        "01 / PRECISION BUILD"),
    ("6. split_accent",        "Pure clarity every frame"),
    ("7. typewriter_doc",      "Recorded in real time_"),
    ("8. stacked_punch",       "PURE / CLARITY"),
]


def _load_font(size: int, bold: bool = True, mono: bool = False, serif: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    if mono:
        cands = [r"C:\Windows\Fonts\consolab.ttf", r"C:\Windows\Fonts\consola.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf"]
    elif serif:
        cands = [r"C:\Windows\Fonts\georgiab.ttf", r"C:\Windows\Fonts\georgia.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"]
    elif bold:
        cands = [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
    else:
        cands = [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    for c in cands:
        if Path(c).exists():
            return ImageFont.truetype(c, size)
    return ImageFont.load_default()


def _hex_rgb(hx: str) -> tuple[int, int, int]:
    h = hx.strip().lstrip("#")
    if len(h) != 6:
        return (245, 201, 106)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _grab_frame(src: Path) -> np.ndarray:
    if src.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}:
        img = cv2.imread(str(src))
        if img is not None:
            return img
    cap = cv2.VideoCapture(str(src))
    total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
    cap.set(cv2.CAP_PROP_POS_FRAMES, min(total - 1, total // 3))
    ok, frame = cap.read()
    cap.release()
    if not ok or frame is None:
        return np.full((720, 405, 3), 24, dtype=np.uint8)
    return frame


def generate_gallery(src: Path, out_png: Path, accent_hex: str = "#f5c96a", brand_name: str = "YOUR BRAND") -> Path:
    frame_bgr = _grab_frame(src)
    frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    acc = _hex_rgb(accent_hex)

    tw, th = 360, 460
    cols, rows = 4, 2
    header_h = 84
    footer_h = 150
    W = cols * tw + (cols + 1) * 20
    H = header_h + rows * th + (rows + 1) * 20 + footer_h
    canvas = Image.new("RGB", (W, H), (12, 15, 20))
    draw = ImageDraw.Draw(canvas)

    draw.text((24, 20), f"STYLE GALLERY — {brand_name.upper()}", font=_load_font(30, True), fill=(248, 250, 252))
    draw.text((24, 54), f"Accent {accent_hex}  ·  Pick a Caption Style #1-8 before your 4K render", font=_load_font(16, False), fill=(148, 163, 184))

    base_tile = Image.fromarray(frame_rgb)
    # Center-crop tile to vertical ratio
    bw, bh = base_tile.size
    target_r = tw / th
    if bw / max(1, bh) > target_r:
        nw = int(bh * target_r)
        left = (bw - nw) // 2
        base_tile = base_tile.crop((left, 0, left + nw, bh))
    else:
        nh = int(bw / target_r)
        top = (bh - nh) // 2
        base_tile = base_tile.crop((0, top, bw, top + nh))
    base_tile = base_tile.resize((tw, th), Image.Resampling.LANCZOS)

    lbl_font = _load_font(14, True)
    for idx, (title, sample) in enumerate(CAP_STYLES):
        r, c = divmod(idx, cols)
        x0 = 20 + c * (tw + 20)
        y0 = header_h + 20 + r * (th + 20)
        tile = base_tile.copy().convert("RGBA")
        ov = Image.new("RGBA", tile.size, (0, 0, 0, 0))
        td = ImageDraw.Draw(ov)

        # Gentle bottom legibility scrim on dark tiles
        td.rectangle((0, th - 150, tw, th), fill=(0, 0, 0, 96))
        td.rectangle((0, 0, tw, 30), fill=(10, 13, 18, 200))
        td.text((12, 7), title, font=lbl_font, fill=acc)

        yc = th - 96
        if idx == 0:  # editorial_frameless
            f = _load_font(22, True)
            td.text((tw // 2, yc), sample, font=f, fill=(255, 255, 255), anchor="mm", stroke_width=2, stroke_fill=(0, 0, 0))
            td.line((tw // 2 - 44, yc + 20, tw // 2 + 44, yc + 20), fill=acc, width=4)
        elif idx == 1:  # cinema_subtitle
            f = _load_font(17, False, serif=True)
            td.text((tw // 2, yc + 8), sample, font=f, fill=(245, 242, 234), anchor="mm", stroke_width=2, stroke_fill=(0, 0, 0))
        elif idx == 2:  # bold_creator
            f = _load_font(28, True)
            td.text((tw // 2, yc), "STOP ", font=f, fill=(255, 255, 255), anchor="rm", stroke_width=3, stroke_fill=(0, 0, 0))
            td.text((tw // 2, yc), "SCROLLING", font=f, fill=acc, anchor="lm", stroke_width=3, stroke_fill=(0, 0, 0))
        elif idx == 3:  # karaoke_highlight
            f = _load_font(20, True)
            td.rounded_rectangle((28, yc - 22, tw - 28, yc + 22), radius=8, fill=(10, 13, 18, 135))
            td.text((tw // 2 + 24, yc), "Watch how ", font=f, fill=(203, 213, 225, 195), anchor="rm")
            td.text((tw // 2 + 28, yc), "FAST", font=f, fill=acc, anchor="lm")
        elif idx == 4:  # minimal_mono
            f = _load_font(16, True, mono=True)
            td.rectangle((26, yc - 18, tw - 26, yc + 18), fill=(8, 10, 14, 150))
            td.text((tw // 2, yc), sample, font=f, fill=(226, 232, 240), anchor="mm")
        elif idx == 5:  # split_accent
            f1 = _load_font(21, False)
            f2 = _load_font(24, True)
            td.text((tw // 2 - 4, yc), "Pure ", font=f1, fill=(248, 250, 252), anchor="rm", stroke_width=2, stroke_fill=(0, 0, 0))
            td.text((tw // 2 + 2, yc), "CLARITY", font=f2, fill=acc, anchor="lm", stroke_width=2, stroke_fill=(0, 0, 0))
        elif idx == 6:  # typewriter_doc
            f = _load_font(18, False, mono=True)
            td.rectangle((24, yc - 18, tw - 24, yc + 18), fill=(9, 12, 17, 130))
            td.text((tw // 2, yc), sample, font=f, fill=(241, 245, 249), anchor="mm")
        else:  # stacked_punch
            td.text((tw // 2, yc - 18), "PURE", font=_load_font(18, True), fill=(241, 245, 249), anchor="mm", stroke_width=2, stroke_fill=(0, 0, 0))
            td.text((tw // 2, yc + 14), "CLARITY", font=_load_font(30, True), fill=acc, anchor="mm", stroke_width=3, stroke_fill=(0, 0, 0))

        canvas.paste(Image.alpha_composite(tile, ov).convert("RGB"), (x0, y0))

    # Footer strip: 4 sample reusable 4K elements preview
    fy = header_h + rows * th + (rows + 1) * 20
    draw.text((24, fy + 6), "SAMPLE ON-SCREEN ELEMENTS (AUTO-BRANDED TO YOUR ACCENT COLOR)", font=_load_font(14, True), fill=(148, 163, 184))
    ey = fy + 40
    # 1. Chapter Pill
    draw.rectangle((24, ey, 290, ey + 56), fill=(20, 25, 34))
    draw.rectangle((24, ey, 30, ey + 56), fill=acc)
    draw.text((44, ey + 28), "01  CHAPTER PILL", font=_load_font(18, True), fill=(248, 250, 252), anchor="lm")
    # 2. Lower Third
    draw.rectangle((320, ey, 650, ey + 66), fill=(20, 25, 34))
    draw.rectangle((320, ey, 326, ey + 66), fill=acc)
    draw.text((342, ey + 22), "SPEAKER NAME", font=_load_font(20, True), fill=(255, 255, 255), anchor="lm")
    draw.text((342, ey + 46), "ROLE / TITLE", font=_load_font(13, True), fill=acc, anchor="lm")
    # 3. Callout Pin
    draw.ellipse((696, ey + 18, 720, ey + 42), outline=acc, width=4)
    draw.line((720, ey + 30, 790, ey + 30), fill=acc, width=3)
    draw.text((800, ey + 30), "DETAIL PIN", font=_load_font(18, True), fill=(255, 255, 255), anchor="lm")
    # 4. Stat Counter
    draw.rectangle((980, ey, 1280, ey + 66), fill=(20, 25, 34))
    draw.text((1000, ey + 33), "98%", font=_load_font(34, True), fill=acc, anchor="lm")
    draw.text((1095, ey + 33), "REAL METRIC", font=_load_font(15, True), fill=(226, 232, 240), anchor="lm")

    out_png.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_png)
    print(f"STYLE_GALLERY_OK: {out_png}")
    return out_png


def main() -> None:
    ap = argparse.ArgumentParser(description="Generate client-branded Style Gallery PNG (8 captions + 4 elements).")
    ap.add_argument("--video", required=True, help="Video or image frame to preview styles on")
    ap.add_argument("--out", required=True, help="Output PNG path")
    ap.add_argument("--client", default="", help="Optional client slug (reads brand.json accent & name)")
    ap.add_argument("--accent", default="")
    ap.add_argument("--brand", default="")
    args = ap.parse_args()

    acc = args.accent or "#f5c96a"
    brand = args.brand or "YOUR BRAND"
    if args.client:
        bjson = CLIENTS_DIR / safe_slug(args.client) / "brand.json"
        if bjson.exists():
            d = json.loads(bjson.read_text(encoding="utf-8"))
            acc = args.accent or d.get("accent_color") or d.get("accent") or acc
            brand = args.brand or d.get("name") or args.client
    generate_gallery(Path(args.video), Path(args.out), acc, brand)


if __name__ == "__main__":
    main()

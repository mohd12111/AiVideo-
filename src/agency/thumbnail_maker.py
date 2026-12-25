#!/usr/bin/env python3
"""
Best Per-Episode Client Thumbnail & Cover Studio v2 (100% free, zero AI tokens).
Uses OpenCV 5.1 YuNet face detection + sharpness + exposure + composition scoring to pick
the TOP 3 DISTINCT frames inside that exact video episode, then renders:
  - 3 high-converting styles:
      1. minimal_editorial  (16:9, 9:16, 1:1)
      2. bold_split_accent  (16:9, 9:16)
      3. cinematic_centered (16:9, 9:16)
  - Subtle contrast + clarity boost (thumbnails pop on small mobile screens!)
  - Auto-reads client brand.json accent color & logo when --client is supplied
  - Saves straight into clients/<client>/03_final_deliveries/<project>/thumbnails/
  - Outputs THUMBNAIL_SHEET.png contact-sheet picker so the client picks their favorite!

Usage:
  python ovs.py thumbnail --video ep01.mp4 --title "WHAT IS BEARINGS" --client bmt_impex --project ep01
  python ovs.py thumbnail --video ep01.mp4 --title "HOW IT WORKS" --out-dir thumbs --accent "#f5c96a"
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageEnhance, ImageFont, ImageOps

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "core"))
from paths import CLIENTS_DIR, resolve_project, safe_slug  # noqa: E402

YUNET_MODEL = ROOT / "assets" / "models" / "face_detection_yunet_2023mar.onnx"


def _load_font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    cands = (
        [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "/System/Library/Fonts/Supplemental/Arial Bold.ttf"]
        if bold
        else [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
    )
    for p in cands:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _hex_rgb(hx: str) -> tuple[int, int, int]:
    h = hx.strip().lstrip("#")
    if len(h) != 6:
        return (245, 201, 106)
    return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def _pick_top_frames(video_path: Path, count: int = 3, samples: int = 24) -> list[tuple[float, float, Image.Image, tuple[float, float]]]:
    """Return top `count` distinct, sharpest, well-exposed, face-friendly frames as (score, sec, PIL.Image, (cx, cy))."""
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {video_path}")
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 640
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 360
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
    step = max(1, total // max(1, samples))
    min_gap = max(1, total // (count * 2 + 2))

    det = cv2.FaceDetectorYN.create(str(YUNET_MODEL), "", (480, max(160, int(480 * h / max(1, w)))), 0.55) if YUNET_MODEL.exists() else None
    candidates: list[tuple[float, int, float, Image.Image, tuple[float, float]]] = []

    for idx in range(step, max(step + 1, total - step // 2), step):
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        sh = max(160, int(480 * h / max(1, w)))
        small = cv2.resize(frame, (480, sh), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        lum = float(gray.mean())
        exp = max(0.0, 1.0 - abs(lum - 122.0) / 130.0)
        sat = float(cv2.cvtColor(small, cv2.COLOR_BGR2HSV)[:, :, 1].mean()) / 255.0

        face_bonus = 1.0
        face_center = (0.5, 0.35)
        if det is not None:
            _, faces = det.detect(small)
            if faces is not None and len(faces) > 0:
                best_f = max(faces, key=lambda f: f[2] * f[3])
                area_r = (best_f[2] * best_f[3]) / max(1, 480 * sh)
                face_bonus = 1.35 + min(0.45, area_r * 2.5)
                fx, fy, fw, fh = [max(0, int(v)) for v in best_f[:4]]
                face_center = (
                    max(0.1, min(0.9, (fx + fw * 0.5) / 480.0)),
                    max(0.08, min(0.85, (fy + fh * 0.42) / sh)),
                )
                fg = gray[fy : min(sh, fy + fh), fx : min(480, fx + fw)]
                if fg.size > 120:
                    sharp = 0.45 * sharp + 0.55 * float(cv2.Laplacian(fg, cv2.CV_64F).var())

        score = sharp * (0.40 + 0.50 * exp + 0.10 * sat) * face_bonus
        pil_img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        candidates.append((score, idx, round(idx / fps, 2), pil_img, face_center))
    cap.release()

    if not candidates:
        raise RuntimeError("No readable frame found in video")

    candidates.sort(key=lambda x: -x[0])
    chosen: list[tuple[float, float, Image.Image, tuple[float, float]]] = []
    chosen_idxs: list[int] = []
    for sc, idx, sec, img, fc in candidates:
        if all(abs(idx - ci) >= min_gap for ci in chosen_idxs):
            chosen.append((round(float(sc), 1), float(sec), img, fc))
            chosen_idxs.append(idx)
            if len(chosen) >= count:
                break
    while len(chosen) < count:
        sc, _, sec, img, fc = candidates[min(len(candidates) - 1, len(chosen))]
        chosen.append((round(float(sc), 1), float(sec), img, fc))
    return chosen


def _polish_base(frame: Image.Image, size: tuple[int, int], centering: tuple[float, float] = (0.5, 0.35)) -> Image.Image:
    base = ImageOps.fit(frame, size, method=Image.Resampling.LANCZOS, centering=centering)
    # Subtle mobile-feed pop (never over-processed!)
    base = ImageEnhance.Contrast(base).enhance(1.08)
    base = ImageEnhance.Color(base).enhance(1.06)
    base = ImageEnhance.Sharpness(base).enhance(1.16)
    return base.convert("RGBA")


def _wrap_title(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.ImageFont, max_w: int) -> list[str]:
    words = text.upper().split()
    lines, cur = [], []
    for wd in words:
        trial = " ".join(cur + [wd])
        bb = draw.textbbox((0, 0), trial, font=font)
        if bb[2] - bb[0] <= max_w or not cur:
            cur.append(wd)
        else:
            lines.append(" ".join(cur))
            cur = [wd]
    if cur:
        lines.append(" ".join(cur))
    return lines[:3]


def _paste_logo(ov: Image.Image, logo_path: Path | None, w: int, h: int) -> None:
    if logo_path and logo_path.exists():
        lg = Image.open(logo_path).convert("RGBA")
        lg.thumbnail((int(w * 0.22), int(h * 0.11)), Image.Resampling.LANCZOS)
        ov.paste(lg, (int(w * 0.05), int(h * 0.05)), lg)


def _compose_style(
    frame: Image.Image,
    size: tuple[int, int],
    title: str,
    subtitle: str,
    accent: str,
    logo: Path | None,
    style: str,
    centering: tuple[float, float] = (0.5, 0.35),
) -> Image.Image:
    w, h = size
    acc = _hex_rgb(accent)
    canvas = _polish_base(frame, size, centering=centering)
    ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dr = ImageDraw.Draw(ov)

    if style == "minimal_editorial":
        start_y = int(h * 0.54)
        for y in range(start_y, h):
            a = int(212 * ((y - start_y) / max(1, h - start_y)) ** 1.25)
            dr.line((0, y, w, y), fill=(9, 12, 18, a))
        font = _load_font(max(42, int(min(w, h) * 0.085)), True)
        lines = _wrap_title(dr, title, font, int(w * 0.86))
        lh = int(font.size * 1.08)
        y_top = h - int(h * 0.09) - lh * len(lines)
        for li, ln in enumerate(lines):
            dr.text((w // 2, y_top + li * lh), ln, font=font, fill=(248, 250, 252, 255), anchor="ma", stroke_width=3, stroke_fill=(0, 0, 0, 210))
        bar_w = int(min(w * 0.28, 260))
        dr.rectangle((w // 2 - bar_w // 2, y_top + len(lines) * lh + 8, w // 2 + bar_w // 2, y_top + len(lines) * lh + 15), fill=(*acc, 255))

    elif style == "bold_split_accent":
        start_y = int(h * 0.48)
        for y in range(start_y, h):
            a = int(225 * ((y - start_y) / max(1, h - start_y)) ** 1.1)
            dr.line((0, y, w, y), fill=(8, 10, 14, a))
        words = title.upper().split()
        font = _load_font(max(48, int(min(w, h) * 0.105)), True)
        lines = _wrap_title(dr, title, font, int(w * 0.88))
        lh = int(font.size * 1.04)
        y_top = h - int(h * 0.10) - lh * len(lines)
        for li, ln in enumerate(lines):
            col = (*acc, 255) if (li == len(lines) - 1 and len(words) >= 1) else (255, 255, 255, 255)
            dr.text((int(w * 0.06), y_top + li * lh), ln, font=font, fill=col, stroke_width=4, stroke_fill=(0, 0, 0, 225))
        dr.rectangle((int(w * 0.06), y_top - 16, int(w * 0.06) + 90, y_top - 9), fill=(*acc, 255))

    else:  # cinematic_centered
        dr.rectangle((0, 0, w, h), fill=(8, 10, 14, 92))
        font = _load_font(max(46, int(min(w, h) * 0.095)), True)
        sub_f = _load_font(max(20, int(min(w, h) * 0.032)), True)
        lines = _wrap_title(dr, title, font, int(w * 0.86))
        lh = int(font.size * 1.08)
        cy = int(h * 0.56) - (lh * len(lines)) // 2
        if subtitle:
            dr.text((w // 2, cy - int(sub_f.size * 1.6)), subtitle.upper(), font=sub_f, fill=(*acc, 255), anchor="ma")
        for li, ln in enumerate(lines):
            dr.text((w // 2, cy + li * lh), ln, font=font, fill=(248, 250, 252, 255), anchor="ma", stroke_width=3, stroke_fill=(0, 0, 0, 215))

    _paste_logo(ov, logo, w, h)
    return Image.alpha_composite(canvas, ov).convert("RGB")


def generate_thumbnails(
    video: Path,
    out_dir: Path,
    title: str,
    accent: str = "#f5c96a",
    logo: Path | None = None,
    subtitle: str = "",
) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    top_frames = _pick_top_frames(video, count=3)
    styles = ("minimal_editorial", "bold_split_accent", "cinematic_centered")
    exported: list[dict] = []

    sheet_tiles: list[Image.Image] = []
    for i, (st, (score, sec, img, fc)) in enumerate(zip(styles, top_frames), 1):
        wide_p = out_dir / f"THUMB_0{i}_{st}_16x9.png"
        vert_p = out_dir / f"COVER_0{i}_{st}_9x16.png"
        wide_img = _compose_style(img, (1280, 720), title, subtitle, accent, logo, st, centering=fc)
        vert_img = _compose_style(img, (1080, 1920), title, subtitle, accent, logo, st, centering=fc)
        wide_img.save(wide_p)
        vert_img.save(vert_p)
        if i == 1:
            sq_p = out_dir / "COVER_01_minimal_editorial_1x1.png"
            _compose_style(img, (1080, 1080), title, subtitle, accent, logo, st, centering=fc).save(sq_p)
            # Also write convenient canonical filenames pointing to best #1 option
            wide_img.save(out_dir / "THUMBNAIL_16x9.png")
            vert_img.save(out_dir / "COVER_9x16.png")
        tile = wide_img.resize((560, 315), Image.Resampling.LANCZOS)
        td = ImageDraw.Draw(tile)
        td.rectangle((0, 0, 560, 34), fill=(10, 13, 18))
        td.text((12, 8), f"OPTION {i}: {st.upper()}  ({sec:.1f}s | score {score})", font=_load_font(15, True), fill=_hex_rgb(accent))
        sheet_tiles.append(tile)
        exported.append({"option": i, "style": st, "at_sec": sec, "score": score, "wide": str(wide_p), "vertical": str(vert_p)})

    # Build one clean picker sheet PNG
    W, H = 560 * 3 + 4 * 20, 315 + 110
    sheet = Image.new("RGB", (W, H), (12, 15, 20))
    sd = ImageDraw.Draw(sheet)
    sd.text((20, 18), f"BEST EPISODE THUMBNAILS — {title.upper()}", font=_load_font(26, True), fill=(248, 250, 252))
    sd.text((20, 52), "Top 3 sharpest, face-scored moments from this video  ·  16:9 + 9:16 + 1:1 saved in folder", font=_load_font(15, False), fill=(148, 163, 184))
    for i, tile in enumerate(sheet_tiles):
        sheet.paste(tile, (20 + i * 580, 88))
    sheet_path = out_dir / "THUMBNAIL_SHEET.png"
    sheet.save(sheet_path)

    meta = {"video": str(video), "title": title, "out_dir": str(out_dir), "sheet": str(sheet_path), "options": exported}
    (out_dir / "thumbnails_manifest.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"THUMBNAILS_OK: 3 styles (16:9, 9:16, 1:1) + THUMBNAIL_SHEET.png -> {out_dir}")
    return meta


def main() -> None:
    ap = argparse.ArgumentParser(description="Best per-episode client thumbnails (3 face-scored styles + picker sheet).")
    ap.add_argument("--video", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--subtitle", default="")
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--client", default="")
    ap.add_argument("--project", default="")
    ap.add_argument("--accent", default="")
    ap.add_argument("--logo", default="")
    args = ap.parse_args()

    accent = args.accent or "#f5c96a"
    logo = Path(args.logo) if args.logo else None
    out_dir = Path(args.out_dir) if args.out_dir else None

    if args.client:
        cdir = CLIENTS_DIR / safe_slug(args.client)
        bj = cdir / "brand.json"
        if bj.exists():
            d = json.loads(bj.read_text(encoding="utf-8"))
            accent = args.accent or d.get("accent_color") or d.get("accent") or accent
        if not logo:
            lg_dir = cdir / "assets" / "logos"
            if lg_dir.exists():
                found = sorted(f for f in lg_dir.iterdir() if f.is_file() and f.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"})
                if found:
                    logo = found[0]
        if not out_dir:
            proj = resolve_project(args.project or Path(args.video).stem, client=args.client, must_exist=False)
            out_dir = proj.deliveries_dir / "thumbnails"

    if not out_dir:
        out_dir = Path(args.video).resolve().parent / "thumbnails"

    generate_thumbnails(Path(args.video), out_dir, args.title, accent, logo, args.subtitle)


if __name__ == "__main__":
    main()

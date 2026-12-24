#!/usr/bin/env python3
"""
Universal Business Ad Asset & Brand Analyzer (zero AI tokens, zero cloud APIs).
Scans any campaign folder containing MIXED uploads (photos, videos, logo, ad_brief.json):
  - Extracts dominant brand colors & readable accent hex straight from logo / hero photos
  - Scores every image & video for sharpness (Laplacian variance), resolution & exposure
  - Auto-ranks the sharpest hero asset for the 0–2s pattern-interrupt hook
  - Optionally generates transparent product cutouts via rembg (--cutouts)
Outputs: ad_analysis.json

Usage:
  python ovs.py ad-analyze ad_campaign_01
  python ovs.py ad-analyze ad_campaign_01 --cutouts
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}


def _rgb_to_hex(rgb: np.ndarray) -> str:
    r, g, b = [int(np.clip(round(x), 0, 255)) for x in rgb]
    return f"#{r:02x}{g:02x}{b:02x}"


def _extract_palette(img_paths: list[Path], k: int = 4) -> list[str]:
    samples = []
    for p in img_paths[:4]:
        img = cv2.imread(str(p))
        if img is None:
            continue
        rgb = cv2.cvtColor(cv2.resize(img, (96, 96)), cv2.COLOR_BGR2RGB).reshape(-1, 3)
        # Filter near-pure black/white background pixels so brand colors win
        lum = rgb.mean(axis=1)
        keep = rgb[(lum > 24) & (lum < 238)]
        if len(keep) > 30:
            samples.append(keep)
    if not samples:
        return ["#0f172a", "#f5c96a", "#e13838", "#f8fafc"]
    data = np.float32(np.concatenate(samples, axis=0))
    k_eff = min(k, len(data))
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 15, 1.0)
    _, labels, centers = cv2.kmeans(data, k_eff, None, criteria, 4, cv2.KMEANS_PP_CENTERS)
    counts = np.bincount(labels.flatten(), minlength=k_eff)
    order = np.argsort(-counts)
    return [_rgb_to_hex(centers[i]) for i in order]


def _pick_accent(palette: list[str]) -> str:
    best, best_sat = "#f5c96a", -1.0
    for hx in palette:
        r, g, b = int(hx[1:3], 16) / 255.0, int(hx[3:5], 16) / 255.0, int(hx[5:7], 16) / 255.0
        mx, mn = max(r, g, b), min(r, g, b)
        sat = (mx - mn) / mx if mx > 1e-3 else 0.0
        if mx > 0.35 and sat > best_sat:
            best, best_sat = hx, sat
    return best


def _score_frame(frame: np.ndarray) -> dict:
    h, w = frame.shape[:2]
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    mean_lum = float(gray.mean())
    # Ideal mid-exposure sits around 95–165; penalize severely blown/dark frames
    exp_score = max(0.0, 1.0 - abs(mean_lum - 125.0) / 130.0)
    res_score = min(1.0, (w * h) / (1080 * 1080))
    sharp_score = min(1.0, sharp / 350.0)
    total = round(100.0 * (0.45 * sharp_score + 0.30 * res_score + 0.25 * exp_score), 1)
    orient = "portrait" if h > w * 1.08 else ("landscape" if w > h * 1.08 else "square")
    return {
        "width": w, "height": h, "orientation": orient,
        "sharpness": round(sharp, 1), "brightness": round(mean_lum, 1), "score": total,
    }


def _probe_video(path: Path) -> dict | None:
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        return None
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    n_frames = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
    cap.set(cv2.CAP_PROP_POS_FRAMES, n_frames // 3)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        return None
    stats = _score_frame(frame)
    stats["duration_sec"] = round(n_frames / fps, 2)
    stats["type"] = "video"
    stats["file"] = str(path)
    stats["name"] = path.name
    return stats


def _probe_image(path: Path) -> dict | None:
    img = cv2.imread(str(path))
    if img is None:
        return None
    stats = _score_frame(img)
    stats["duration_sec"] = 0.0
    stats["type"] = "logo" if "logo" in path.stem.lower() else "image"
    stats["file"] = str(path)
    stats["name"] = path.name
    return stats


def analyze_campaign(campaign_dir: Path, make_cutouts: bool = False, out_json: Path | None = None) -> dict:
    if not campaign_dir.exists():
        raise FileNotFoundError(f"Campaign folder not found: {campaign_dir}")

    brief_path = campaign_dir / "ad_brief.json"
    brief = json.loads(brief_path.read_text(encoding="utf-8")) if brief_path.exists() else {}

    assets: list[dict] = []
    logos: list[Path] = []
    hero_imgs: list[Path] = []

    for f in sorted(campaign_dir.iterdir()):
        if not f.is_file():
            continue
        ext = f.suffix.lower()
        if ext in IMAGE_EXTS:
            info = _probe_image(f)
            if info:
                assets.append(info)
                (logos if info["type"] == "logo" else hero_imgs).append(f)
        elif ext in VIDEO_EXTS:
            info = _probe_video(f)
            if info:
                assets.append(info)

    media_assets = [a for a in assets if a["type"] in ("image", "video")]
    media_assets.sort(key=lambda a: a["score"], reverse=True)

    palette = _extract_palette(logos + hero_imgs)
    accent = brief.get("brand_color") or _pick_accent(palette)

    cutouts: list[str] = []
    if make_cutouts and hero_imgs:
        cut_dir = campaign_dir / "_cutouts"
        cut_dir.mkdir(exist_ok=True)
        cut_script = ROOT / "src" / "media" / "local_cutout.py"
        for img_p in hero_imgs[:3]:
            dst = cut_dir / f"{img_p.stem}_cutout.png"
            try:
                subprocess.run([sys.executable, str(cut_script), str(img_p), str(dst)], check=True)
                if dst.exists():
                    cutouts.append(str(dst))
            except Exception as exc:
                print(f"WARN cutout failed for {img_p.name}: {exc}", file=sys.stderr)

    analysis = {
        "campaign": campaign_dir.name,
        "business_name": brief.get("business_name", campaign_dir.name),
        "business_type": brief.get("business_type", "general_clean"),
        "palette": palette,
        "recommended_accent": accent,
        "has_logo": len(logos) > 0,
        "logo_file": str(logos[0]) if logos else "",
        "video_count": sum(1 for a in media_assets if a["type"] == "video"),
        "image_count": sum(1 for a in media_assets if a["type"] == "image"),
        "best_hook_asset": media_assets[0]["name"] if media_assets else "",
        "ranked_assets": media_assets,
        "cutouts": cutouts,
        "brief": brief,
    }
    if out_json:
        target = out_json
    else:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
        from paths import resolve_project
        target = resolve_project(str(campaign_dir), must_exist=False).analysis_dir / "ad_analysis.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(analysis, indent=2), encoding="utf-8")
    print(f"AD_ANALYZE_OK: {len(media_assets)} assets, hero={analysis['best_hook_asset']}, accent={accent} -> {target}")
    return analysis


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("campaign", help="Campaign name, '<client>/<campaign>', or full folder path")
    ap.add_argument("--client", default="", help="Client slug inside clients/")
    ap.add_argument("--cutouts", action="store_true", help="Generate rembg product cutouts for top 3 images")
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))
    from paths import resolve_project
    proj = resolve_project(args.campaign, client=args.client or None, must_exist=True)
    out_p = Path(args.out) if args.out else (proj.analysis_dir / "ad_analysis.json")
    analyze_campaign(proj.raw_dir, args.cutouts, out_p)


if __name__ == "__main__":
    main()

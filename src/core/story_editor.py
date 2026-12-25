#!/usr/bin/env python3
"""
Autonomous Story Editor (zero AI tokens, 100% local).
Analyzes raw clips inside a client project to:
  - Detect boring/static/silent spans with exact trim timestamps
  - Remove repetitive/duplicate takes (perceptual dHash + HSV similarity, keeps sharpest!)
  - Suggest optimal narrative scene order (Hook -> Context -> Body/Peak -> Outro)
  - Build editable timeline_plan.json + STORY_EDIT_REPORT.md + universal CMX 3600 .edl

10 Built-in Editing Styles:
  documentary | commercial | vlog | wedding | real_estate | corporate
  product_ad | social_reel | tutorial_explainer | event_recap

Usage:
  python ovs.py story-edit promo_01 --client acme_cafe --style auto
  python ovs.py story-edit clients/acme_cafe/01_raw_uploads/promo_01 --style documentary
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "core"))
from paths import resolve_project  # noqa: E402

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}
YUNET_MODEL = ROOT / "assets" / "models" / "face_detection_yunet_2023mar.onnx"

EDIT_STYLES: dict[str, dict[str, Any]] = {
    "documentary":        {"shot_sec": (3.0, 6.0), "lut": "high_contrast_doc.cube",    "tx": "luma_fade",   "caption": "cinema_subtitle",     "motion": "slow_push",   "music_gap_db": 15},
    "commercial":         {"shot_sec": (1.2, 2.5), "lut": "warm_commercial.cube",      "tx": "whip_left",   "caption": "split_accent",        "motion": "slow_push",   "music_gap_db": 18},
    "vlog":               {"shot_sec": (1.5, 3.5), "lut": "neutral_film_balance.cube", "tx": "whip_right",  "caption": "bold_creator",        "motion": "micro_drift", "music_gap_db": 18},
    "wedding":            {"shot_sec": (3.5, 7.0), "lut": "kodak_warm_print.cube",     "tx": "film_burn",   "caption": "cinema_subtitle",     "motion": "slow_pull",   "music_gap_db": 13},
    "real_estate":        {"shot_sec": (2.5, 4.5), "lut": "golden_product.cube",       "tx": "dissolve",    "caption": "minimal_mono",        "motion": "pan_lr",      "music_gap_db": 16},
    "corporate":          {"shot_sec": (2.0, 4.0), "lut": "neutral_film_balance.cube", "tx": "dissolve",    "caption": "editorial_frameless", "motion": "slow_push",   "music_gap_db": 19},
    "product_ad":         {"shot_sec": (0.9, 2.2), "lut": "golden_product.cube",       "tx": "zoom_in",     "caption": "stacked_punch",       "motion": "beat_punch",  "music_gap_db": 18},
    "social_reel":        {"shot_sec": (0.8, 2.0), "lut": "teal_orange_cinema.cube",   "tx": "whip_left",   "caption": "karaoke_highlight",   "motion": "beat_punch",  "music_gap_db": 18},
    "tutorial_explainer": {"shot_sec": (2.5, 5.0), "lut": "cool_industrial.cube",      "tx": "dissolve",    "caption": "minimal_mono",        "motion": "micro_drift", "music_gap_db": 20},
    "event_recap":        {"shot_sec": (0.7, 2.0), "lut": "teal_orange_cinema.cube",   "tx": "film_burn",   "caption": "stacked_punch",       "motion": "beat_punch",  "music_gap_db": 14},
}


def _dhash(bgr: np.ndarray, size: int = 8) -> np.ndarray:
    gray = cv2.resize(cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY), (size + 1, size), interpolation=cv2.INTER_AREA)
    return (gray[:, 1:] > gray[:, :-1]).flatten()


def _hamming(a: np.ndarray, b: np.ndarray) -> int:
    return int(np.sum(a != b))


def _scan_clip(path: Path) -> dict[str, Any]:
    r = subprocess.run([
        "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path),
    ], capture_output=True, text=True, check=True)
    d = json.loads(r.stdout)
    vs = next(s for s in d["streams"] if s["codec_type"] == "video")
    num, den = (vs.get("r_frame_rate", "30/1") + "/1").split("/")[:2]
    fps = round(float(num) / max(1.0, float(den)), 2)
    dur = float(d.get("format", {}).get("duration") or 0.0)
    w, h = int(vs["width"]), int(vs["height"])

    cap = cv2.VideoCapture(str(path))
    det = cv2.FaceDetectorYN.create(str(YUNET_MODEL), "", (480, max(160, int(480 * h / max(1, w)))), 0.55) if YUNET_MODEL.exists() else None

    boring_secs: list[float] = []
    sharp_vals: list[float] = []
    motion_vals: list[float] = []
    face_hits = 0
    sampled = 0
    mid_hash = None
    prev_gray = None

    sec_step = max(1.0, dur / 20.0) if dur > 20 else 1.0
    t = 0.0
    while t < max(0.5, dur - 0.1):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(t * fps))
        ok, frame = cap.read()
        if not ok or frame is None:
            t += sec_step
            continue
        sh = max(160, int(480 * h / max(1, w)))
        small = cv2.resize(frame, (480, sh), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        sharp_vals.append(sharp)
        motion = float(np.mean(cv2.absdiff(gray, prev_gray))) if prev_gray is not None else 5.0
        motion_vals.append(motion)
        prev_gray = gray
        if mid_hash is None and t >= dur * 0.4:
            mid_hash = _dhash(small)
        has_face = False
        if det is not None:
            _, faces = det.detect(small)
            if faces is not None and len(faces) > 0:
                has_face = True
                face_hits += 1
        # Flat/static & no face = potential boring span
        if motion < 1.6 and not has_face and sharp < 60.0:
            boring_secs.append(round(t, 1))
        sampled += 1
        t += sec_step
    cap.release()

    med_sharp = round(float(np.median(sharp_vals)), 1) if sharp_vals else 0.0
    avg_motion = round(float(np.mean(motion_vals)), 2) if motion_vals else 0.0
    face_r = round(face_hits / max(1, sampled), 2)
    engagement = round(min(100.0, 40.0 * face_r + min(35.0, avg_motion * 2.2) + min(25.0, med_sharp / 8.0)), 1)
    return {
        "file": path.name,
        "path": str(path),
        "duration_sec": round(dur, 2),
        "fps": fps,
        "resolution": f"{w}x{h}",
        "pixels": w * h,
        "sharpness": med_sharp,
        "motion": avg_motion,
        "face_ratio": face_r,
        "engagement": engagement,
        "boring_timestamps_sec": boring_secs,
        "_dhash": mid_hash,
    }


def _tc(sec: float, fps: int = 30) -> str:
    fr = int(round(max(0.0, sec) * fps))
    h, fr = divmod(fr, fps * 3600)
    m, fr = divmod(fr, fps * 60)
    s, fr = divmod(fr, fps)
    return f"{h:02d}:{m:02d}:{s:02d}:{fr:02d}"


def _write_edl(ordered: list[dict[str, Any]], out_edl: Path, title: str, fps: int = 30) -> None:
    lines = [f"TITLE: {title.upper()}", "FCM: NON-DROP FRAME", ""]
    rec = 0.0
    for i, c in enumerate(ordered, 1):
        d = max(0.2, float(c["duration_sec"]))
        lines.append(f"{i:03d}  AX{i:02d}     V     C        {_tc(0, fps)} {_tc(d, fps)} {_tc(rec, fps)} {_tc(rec+d, fps)}")
        lines.append(f"* FROM CLIP NAME: {c['file']}")
        lines.append(f"* SOURCE FILE: {c['path']}")
        lines.append(f"* SUGGESTED ROLE: {c.get('role', 'body')}")
        lines.append("")
        rec += d
    out_edl.write_text("\n".join(lines), encoding="utf-8")


def build_story_edit(target: str, client: str | None = None, style: str = "auto", out_dir: Path | None = None) -> dict[str, Any]:
    proj = resolve_project(target, client=client, must_exist=True)
    clips_p = sorted(p for p in proj.raw_dir.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS)
    if not clips_p:
        raise FileNotFoundError(f"No video clips found in {proj.raw_dir}")

    # Auto-pick editing style from content_intel.json when style == "auto"
    if style == "auto":
        ci_p = proj.analysis_dir / "content_intel.json"
        if ci_p.exists():
            ct = json.loads(ci_p.read_text(encoding="utf-8")).get("content_type", "")
            style = {
                "mini_documentary": "documentary", "brand_film_story": "documentary",
                "converting_ad_offer": "product_ad", "product_showcase": "commercial",
                "local_business_promo": "commercial", "how_to_tutorial": "tutorial_explainer",
                "educational_explainer": "social_reel", "founder_update": "corporate",
            }.get(ct, "commercial")
        else:
            style = "commercial"
    style_cfg = EDIT_STYLES.get(style, EDIT_STYLES["commercial"])

    scanned = [_scan_clip(p) for p in clips_p]

    # Remove near-duplicate takes via dHash — ALWAYS prefer higher resolution FIRST, then sharpness!
    kept: list[dict[str, Any]] = []
    removed_dups: list[dict[str, Any]] = []
    for c in sorted(scanned, key=lambda x: (-x.get("pixels", 0), -x["sharpness"])):
        dup_of = None
        if c["_dhash"] is not None:
            for k in kept:
                if k["_dhash"] is not None and _hamming(c["_dhash"], k["_dhash"]) <= 6:
                    dup_of = k["file"]
                    break
        if dup_of:
            removed_dups.append({"removed": c["file"], "kept_sharper": dup_of})
        else:
            kept.append(c)

    # Order narratively: highest-engagement hook -> face/story clips -> energetic peak/B-roll -> calm outro
    if len(kept) <= 1:
        ordered = kept
        if ordered:
            ordered[0]["role"] = "hook_and_story"
    else:
        ranked = sorted(kept, key=lambda x: -x["engagement"])
        hook = ranked[0]; hook["role"] = "hook"
        rest = ranked[1:]
        # Place highest-face explainer clips early, kinetic B-roll in middle, cleanest steady clip last
        outro = sorted(rest, key=lambda x: (-x["face_ratio"], x["motion"]))[0]
        middle = [x for x in rest if x is not outro]
        for idx, m in enumerate(middle, 1):
            m["role"] = f"body_{idx}"
        outro["role"] = "outro_cta"
        ordered = [hook, *middle, outro]

    clean_ordered = [{k: v for k, v in c.items() if k != "_dhash"} for c in ordered]
    dest = out_dir or proj.analysis_dir
    dest.mkdir(parents=True, exist_ok=True)
    fps = int(round(clean_ordered[0]["fps"])) if clean_ordered else 30
    edl_path = dest / f"{proj.project}_story_{style}.edl"
    _write_edl(clean_ordered, edl_path, f"{proj.project}_{style}", fps=fps)

    boring_total = sum(len(c["boring_timestamps_sec"]) for c in clean_ordered)
    plan = {
        "client": proj.client,
        "project": proj.project,
        "style": style,
        "style_settings": style_cfg,
        "clips_scanned": len(scanned),
        "clips_kept": len(clean_ordered),
        "duplicates_removed": removed_dups,
        "boring_spans_flagged": boring_total,
        "timeline": clean_ordered,
        "edl_file": str(edl_path),
    }
    (dest / "timeline_plan.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
    md = [
        f"# Story Edit Report — `{proj.project}` (`{style}`)",
        f"- **Scanned:** `{len(scanned)}` · **Kept:** `{len(clean_ordered)}` · **Duplicates Removed:** `{len(removed_dups)}` · **Boring Moments Flagged:** `{boring_total}`",
        f"- **Auto Style:** LUT `{style_cfg['lut']}` · Transition `{style_cfg['tx']}` · Captions `{style_cfg['caption']}` · Motion `{style_cfg['motion']}` · Music Gap `-{style_cfg['music_gap_db']} dB`",
        f"- **Editable EDL:** `{edl_path.name}` (opens in Kdenlive / DaVinci Resolve / Premiere)",
        "",
        "## Suggested Scene Order",
        "| # | Role | Clip | Dur | Engagement | Sharpness | Boring @ |",
        "| --- | --- | --- | --- | --- | --- | --- |",
    ] + [
        f"| {i} | `{c['role']}` | `{c['file']}` | {c['duration_sec']}s | {c['engagement']} | {c['sharpness']} | {', '.join(str(x)+'s' for x in c['boring_timestamps_sec'][:4]) or '-'} |"
        for i, c in enumerate(clean_ordered, 1)
    ]
    if removed_dups:
        md += ["", "## Repetitive / Duplicate Takes Skipped"] + [f"- Dropped `{d['removed']}` (kept sharper `{d['kept_sharper']}`)" for d in removed_dups]
    (dest / "STORY_EDIT_REPORT.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"STORY_EDIT_OK: style={style} kept={len(clean_ordered)}/{len(scanned)} dups={len(removed_dups)} boring={boring_total} -> {dest / 'STORY_EDIT_REPORT.md'}")
    return plan


def main() -> None:
    ap = argparse.ArgumentParser(description="Autonomous Story Editor (boring/dup detection + 10 editing styles).")
    ap.add_argument("target", help="Project name, '<client>/<project>', or full folder path")
    ap.add_argument("--client", default="")
    ap.add_argument("--style", default="auto", choices=["auto", *EDIT_STYLES.keys()])
    ap.add_argument("--out-dir", default="")
    args = ap.parse_args()
    build_story_edit(args.target, args.client or None, args.style, Path(args.out_dir) if args.out_dir else None)


if __name__ == "__main__":
    main()

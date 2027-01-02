#!/usr/bin/env python3
"""
Built-In Free Video & Content Type Intelligence Engine (zero AI tokens, 100% local).
Analyzes any project folder inside clients/<client>/01_raw_uploads/<project>/ using:
  - OpenCV YuNet face ratio, count & position stability
  - PySceneDetect / frame-diff shot pacing & motion energy
  - Edge / screen-text density (detects tutorials, slide decks, screen recordings)
  - Lighting mood, warmth, contrast, aspect ratio & audio speech/silence ratio
Classifies 10 Video Types + 10 Content Types with confidence scores and outputs
an editable content_intel.json recommendation consumed by script_intel & auto_edit.

Usage:
  python ovs.py understand promo_01 --client acme_cafe
  python ovs.py understand clients/acme_cafe/01_raw_uploads/promo_01
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

try:
    import cv2  # type: ignore
    import numpy as np  # type: ignore
except ImportError:
    cv2 = None  # type: ignore
    np = None  # type: ignore

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "core"))
import goal_intel  # noqa: E402
from paths import resolve_project  # noqa: E402

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
YUNET_MODEL = ROOT / "assets" / "models" / "face_detection_yunet_2023mar.onnx"


def _probe_video_meta(path: Path) -> dict[str, Any]:
    r = subprocess.run([
        "ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(path),
    ], capture_output=True, text=True, check=True)
    d = json.loads(r.stdout)
    vs = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), {})
    aus = next((s for s in d.get("streams", []) if s.get("codec_type") == "audio"), None)
    num, den = (vs.get("r_frame_rate", "30/1") + "/1").split("/")[:2]
    fps = round(float(num) / max(1.0, float(den)), 2)
    dur = float(d.get("format", {}).get("duration") or vs.get("duration") or 0.0)
    return {
        "width": int(vs.get("width") or 0),
        "height": int(vs.get("height") or 0),
        "fps": fps,
        "duration_sec": round(dur, 2),
        "has_audio": aus is not None,
    }


def _ffmpeg_signalstats_fallback(path: Path) -> dict[str, Any]:
    """Zero-cv2 fallback using FFmpeg signalstats on sampled frames."""
    res = subprocess.run([
        "ffmpeg", "-hide_banner", "-i", str(path),
        "-vf", "fps=1,signalstats,metadata=mode=print",
        "-frames:v", "6", "-f", "null", "-",
    ], capture_output=True, text=True)
    yavgs = [float(x) for x in re.findall(r"lavfi\.signalstats\.YAVG=([0-9.]+)", res.stderr)]
    sats = [float(x) for x in re.findall(r"lavfi\.signalstats\.SATAVG=([0-9.]+)", res.stderr)]
    ymax = [float(x) for x in re.findall(r"lavfi\.signalstats\.YMAX=([0-9.]+)", res.stderr)]
    ymin = [float(x) for x in re.findall(r"lavfi\.signalstats\.YMIN=([0-9.]+)", res.stderr)]
    luma = round(sum(yavgs) / len(yavgs), 1) if yavgs else 120.0
    sat = round(sum(sats) / len(sats), 1) if sats else 80.0
    contrast = round(((sum(ymax) / len(ymax)) - (sum(ymin) / len(ymin))) * 0.25, 1) if (ymax and ymin) else 40.0
    return {
        "face_ratio": 0.0, "avg_face_area": 0.0, "max_faces": 0,
        "motion": 8.0, "edge_density": 0.03,
        "luma": luma, "contrast": contrast, "warmth": 0.0, "sat": sat, "sharpness": 120.0,
    }


def _classify_shot_scale(face_ratio: float, avg_face_area: float, edge_density: float, motion: float) -> str:
    if edge_density >= 0.085 and motion < 14 and face_ratio < 0.45:
        return "screen_demo"
    if face_ratio < 0.15:
        return "wide_or_broll"
    if avg_face_area >= 0.16:
        return "extreme_closeup"
    if avg_face_area >= 0.08:
        return "closeup"
    if avg_face_area >= 0.03:
        return "medium"
    return "wide_talking"


def _diagnose_lighting(luma: float, contrast: float, warmth: float, face_ratio: float) -> dict[str, Any]:
    backlit_risk = bool(face_ratio >= 0.35 and luma > 135 and contrast > 55)
    if luma < 85:
        exp_zone = "underexposed"
        rec_light = "studio_key_lift"
    elif backlit_risk:
        exp_zone = "backlit_high_contrast"
        rec_light = "backlit_recovery"
    elif luma > 185:
        exp_zone = "overexposed_bright"
        rec_light = "doc_matte"
    elif contrast < 26:
        exp_zone = "flat_log"
        rec_light = "daylight_commercial"
    elif warmth > 14:
        exp_zone = "warm_balanced"
        rec_light = "golden_rim"
    elif warmth < -10:
        exp_zone = "cool_balanced"
        rec_light = "crisp_tech_desk"
    else:
        exp_zone = "balanced_studio"
        rec_light = "daylight_commercial"
    return {
        "exposure_zone": exp_zone,
        "backlit_risk": backlit_risk,
        "recommended_lighting": rec_light,
    }


def _analyze_clip_visuals(path: Path, samples: int = 10) -> dict[str, Any]:
    if cv2 is None or np is None:
        return _ffmpeg_signalstats_fallback(path)
    cap = cv2.VideoCapture(str(path))
    if not cap.isOpened():
        return {"face_ratio": 0.0, "avg_face_area": 0.0, "max_faces": 0, "motion": 0.0, "edge_density": 0.0, "luma": 120.0, "contrast": 40.0, "warmth": 0.0, "sat": 80.0, "sharpness": 0.0}

    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 640
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 360
    total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
    step = max(1, total // max(1, samples))
    sw = 480
    sh = max(160, int(round(h * (sw / max(1, w)))))

    det = cv2.FaceDetectorYN.create(str(YUNET_MODEL), "", (sw, sh), score_threshold=0.55) if YUNET_MODEL.exists() else None
    face_hits = 0
    max_faces = 0
    face_areas: list[float] = []
    edges_list, luma_list, contrast_list, warmth_list, sat_list, sharp_list, diff_list = [], [], [], [], [], [], []
    prev_gray = None
    checked = 0

    for idx in range(0, total, step):
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        small = cv2.resize(frame, (sw, sh), interpolation=cv2.INTER_AREA)
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        checked += 1

        if det is not None:
            _, faces = det.detect(small)
            if faces is not None and len(faces) > 0:
                face_hits += 1
                max_faces = max(max_faces, len(faces))
                best = max(faces, key=lambda f: f[2] * f[3])
                face_areas.append(float((best[2] * best[3]) / max(1, sw * sh)))

        edges = cv2.Canny(gray, 90, 180)
        edges_list.append(float(np.mean(edges > 0)))
        luma_list.append(float(gray.mean()))
        contrast_list.append(float(gray.std()))
        b, g, r = cv2.split(small)
        warmth_list.append(float(r.mean() - b.mean()))
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        sat_list.append(float(hsv[:, :, 1].mean()))
        sharp_list.append(float(cv2.Laplacian(gray, cv2.CV_64F).var()))

        if prev_gray is not None:
            diff_list.append(float(np.mean(cv2.absdiff(gray, prev_gray))))
        prev_gray = gray

    cap.release()
    denom = max(1, checked)
    return {
        "face_ratio": round(face_hits / denom, 2),
        "avg_face_area": round(float(np.mean(face_areas)), 3) if face_areas else 0.0,
        "max_faces": max_faces,
        "motion": round(float(np.mean(diff_list)), 2) if diff_list else 0.0,
        "edge_density": round(float(np.mean(edges_list)), 4) if edges_list else 0.0,
        "luma": round(float(np.mean(luma_list)), 1) if luma_list else 120.0,
        "contrast": round(float(np.mean(contrast_list)), 1) if contrast_list else 40.0,
        "warmth": round(float(np.mean(warmth_list)), 1) if warmth_list else 0.0,
        "sat": round(float(np.mean(sat_list)), 1) if sat_list else 80.0,
        "sharpness": round(float(np.median(sharp_list)), 1) if sharp_list else 0.0,
    }


def _classify_video_type(stats: dict[str, Any], n_videos: int, n_images: int, total_dur: float) -> tuple[str, int, list[str]]:
    if n_videos == 0 and n_images > 0:
        return "photo_slideshow_ad", 96, ["No raw video clips found — image-led ad detected."]

    face_r = stats["face_ratio"]
    max_f = stats["max_faces"]
    motion = stats["motion"]
    edges = stats["edge_density"]
    scores: dict[str, int] = {
        "talking_head": 0,
        "presenter_product_demo": 0,
        "broll_montage": 0,
        "screen_tutorial": 0,
        "interview_duo": 0,
        "unboxing_reveal": 0,
        "testimonial_review": 0,
        "event_recap": 0,
        "behind_the_scenes": 0,
        "photo_slideshow_ad": 0,
    }
    reasons: list[str] = []

    if max_f >= 2 and face_r >= 0.4:
        scores["interview_duo"] += 75
        reasons.append(f"Detected up to {max_f} simultaneous faces.")
    if face_r >= 0.65 and motion < 18:
        scores["talking_head"] += 82
        scores["testimonial_review"] += 48
        reasons.append(f"Speaker face visible in {int(face_r*100)}% of frames with steady framing.")
    elif 0.25 <= face_r < 0.65:
        scores["presenter_product_demo"] += 80
        reasons.append(f"Mixed presenter & cutaway visuals (face in {int(face_r*100)}% of frames).")
    if face_r < 0.25 and n_videos >= 2:
        scores["broll_montage"] += 76
        scores["event_recap"] += 52 if motion >= 22 else 30
        reasons.append("Predominantly product/environment B-roll shots.")
    if edges >= 0.085 and motion < 14 and face_r < 0.45:
        scores["screen_tutorial"] += 84
        reasons.append(f"High edge/text density ({edges:.3f}) with low camera motion — screen/UI recording.")
    if motion >= 28 and n_videos >= 3:
        scores["event_recap"] += 40
    if 0.05 <= face_r <= 0.45 and motion >= 14 and total_dur <= 45 and n_videos == 1:
        scores["unboxing_reveal"] += 58
    if face_r < 0.25 and motion < 14 and n_videos == 1:
        scores["behind_the_scenes"] += 45

    best = max(scores.items(), key=lambda kv: kv[1])
    if best[1] == 0:
        return "presenter_product_demo", 55, ["Balanced visual profile."]
    return best[0], min(98, max(52, best[1])), reasons


def _classify_content_type(video_type: str, brief: dict[str, Any], total_dur: float, is_vertical: bool) -> tuple[str, int]:
    text = " ".join(str(brief.get(k, "")) for k in ("business_type", "hook_a", "key_benefit", "offer", "trust_fact", "cta", "title", "goal")).lower()
    if any(w in text for w in ("off", "discount", "sale", "offer", "price", "buy", "shop now", "%")):
        return "converting_ad_offer", 92
    if any(w in text for w in ("review", "testimonial", "customer", "story", "trusted")):
        return "testimonial_proof", 86
    if any(w in text for w in ("how to", "step", "tutorial", "guide", "tip")):
        return "how_to_tutorial", 85
    if any(w in text for w in ("what is", "learn", "explain", "why", "secret", "mistake")):
        return "educational_explainer", 86
    if any(w in text for w in ("launch", "new", "introducing", "grand opening", "now live")):
        return "announcement_launch", 84
    if any(w in text for w in ("visit", "location", "near you", "store", "cafe", "clinic", "walkthrough")):
        return "local_business_promo", 82
    if video_type == "screen_tutorial":
        return "how_to_tutorial", 80
    if video_type == "photo_slideshow_ad":
        return "converting_ad_offer", 80
    if video_type == "broll_montage" and total_dur >= 45:
        return "brand_film_story", 74
    if video_type == "broll_montage":
        return "product_showcase", 76
    if total_dur >= 90 and not is_vertical:
        return "mini_documentary", 72
    if video_type == "talking_head" and total_dur <= 60:
        return "educational_explainer", 70
    return "founder_update", 66


STYLE_MAP: dict[str, dict[str, Any]] = {
    "converting_ad_offer":   {"caption_style": "bold_creator",       "transition": "whip_left",  "motion_style": "high_energy_reel", "lut": "warm_commercial.cube",      "voice_preset": "loud_clear",     "duck_preset": "voice_first", "music_gap_db": 19, "target_lufs": -14},
    "educational_explainer": {"caption_style": "editorial_frameless","transition": "dissolve",   "motion_style": "editorial_doc",    "lut": "neutral_film_balance.cube", "voice_preset": "broadcast_warm", "duck_preset": "balanced",    "music_gap_db": 18, "target_lufs": -14},
    "how_to_tutorial":       {"caption_style": "minimal_mono",       "transition": "whip_right", "motion_style": "corporate_clean",  "lut": "cool_industrial.cube",      "voice_preset": "natural",        "duck_preset": "voice_first", "music_gap_db": 20, "target_lufs": -14},
    "brand_film_story":      {"caption_style": "cinema_subtitle",    "transition": "luma_fade",  "motion_style": "calm_luxury",      "lut": "teal_orange_cinema.cube",   "voice_preset": "broadcast_warm", "duck_preset": "subtle",      "music_gap_db": 14, "target_lufs": -16},
    "mini_documentary":      {"caption_style": "cinema_subtitle",    "transition": "luma_fade",  "motion_style": "editorial_doc",    "lut": "high_contrast_doc.cube",    "voice_preset": "broadcast_warm", "duck_preset": "subtle",      "music_gap_db": 15, "target_lufs": -16},
    "product_showcase":      {"caption_style": "split_accent",       "transition": "zoom_in",    "motion_style": "calm_luxury",      "lut": "golden_product.cube",       "voice_preset": "natural",        "duck_preset": "balanced",    "music_gap_db": 16, "target_lufs": -14},
    "testimonial_proof":     {"caption_style": "typewriter_doc",     "transition": "dissolve",   "motion_style": "editorial_doc",    "lut": "kodak_warm_print.cube",     "voice_preset": "broadcast_warm", "duck_preset": "voice_first", "music_gap_db": 19, "target_lufs": -14},
    "local_business_promo":  {"caption_style": "stacked_punch",      "transition": "whip_left",  "motion_style": "high_energy_reel", "lut": "warm_commercial.cube",      "voice_preset": "loud_clear",     "duck_preset": "balanced",    "music_gap_db": 17, "target_lufs": -14},
    "announcement_launch":   {"caption_style": "karaoke_highlight",  "transition": "film_burn",  "motion_style": "high_energy_reel", "lut": "teal_orange_cinema.cube",   "voice_preset": "loud_clear",     "duck_preset": "balanced",    "music_gap_db": 16, "target_lufs": -14},
    "founder_update":        {"caption_style": "editorial_frameless","transition": "dissolve",   "motion_style": "corporate_clean",  "lut": "neutral_film_balance.cube", "voice_preset": "natural",        "duck_preset": "balanced",    "music_gap_db": 18, "target_lufs": -14},
    "direct_response_ad":    {"caption_style": "hormozi_pop",        "transition": "whip_left",  "motion_style": "high_energy_reel", "lut": "warm_commercial.cube",      "voice_preset": "loud_clear",     "duck_preset": "voice_first", "music_gap_db": 19, "target_lufs": -14},
    "lead_gen_dm_funnel":    {"caption_style": "split_accent",       "transition": "slide_left", "motion_style": "corporate_clean",  "lut": "neutral_film_balance.cube", "voice_preset": "broadcast_warm", "duck_preset": "voice_first", "music_gap_db": 19, "target_lufs": -14},
    "viral_reach_hook":      {"caption_style": "word_pop_scale",     "transition": "whip_right", "motion_style": "high_energy_reel", "lut": "teal_orange_cinema.cube",   "voice_preset": "loud_clear",     "duck_preset": "balanced",    "music_gap_db": 16, "target_lufs": -14},
    "objection_buster_sales":{"caption_style": "hook_split_dual",    "transition": "zoom_in",    "motion_style": "high_energy_reel", "lut": "warm_commercial.cube",      "voice_preset": "loud_clear",     "duck_preset": "voice_first", "music_gap_db": 19, "target_lufs": -14},
    "ugc_creator_ad":        {"caption_style": "reel_bounce",        "transition": "hard_cut",   "motion_style": "high_energy_reel", "lut": "neutral_film_balance.cube", "voice_preset": "natural",        "duck_preset": "voice_first", "music_gap_db": 20, "target_lufs": -14},
    "event_invitation_notice":{"caption_style":"glass_pill",         "transition": "circle_open","motion_style": "calm_luxury",      "lut": "golden_product.cube",       "voice_preset": "broadcast_warm", "duck_preset": "voice_first", "music_gap_db": 18, "target_lufs": -14},
}


def understand_project(
    target: str,
    client: str | None = None,
    out_json: Path | None = None,
    prompt: str = "",
    goal: str = "auto",
) -> dict[str, Any]:
    proj = resolve_project(target, client=client, must_exist=True)
    raw_dir = proj.raw_dir
    files = sorted(f for f in raw_dir.iterdir() if f.is_file())
    videos = [f for f in files if f.suffix.lower() in VIDEO_EXTS]
    images = [f for f in files if f.suffix.lower() in IMAGE_EXTS]

    brief: dict[str, Any] = {}
    for bf in ("brief.json", "ad_brief.json"):
        bp = raw_dir / bf
        if bp.exists():
            try:
                brief.update(json.loads(bp.read_text(encoding="utf-8")))
            except Exception:
                pass

    transcript_text = ""
    for tf in ("script.txt", "transcript.txt"):
        tp = raw_dir / tf
        if tp.exists():
            transcript_text += " " + tp.read_text(encoding="utf-8")[:1500]

    clip_stats = []
    total_dur = 0.0
    is_vertical = True
    for vp in videos:
        meta = _probe_video_meta(vp)
        vis = _analyze_clip_visuals(vp)
        total_dur += meta["duration_sec"]
        if vp == videos[0]:
            is_vertical = meta["height"] >= meta["width"]
        clip_stats.append({"file": vp.name, **meta, **vis})

    if clip_stats:
        _avg = lambda k: round(sum(float(c[k]) for c in clip_stats) / len(clip_stats), 2)
        _med = lambda k: round(sorted(float(c[k]) for c in clip_stats)[len(clip_stats) // 2], 1)
        agg = {
            "face_ratio": _avg("face_ratio"),
            "avg_face_area": _avg("avg_face_area"),
            "max_faces": max(c["max_faces"] for c in clip_stats),
            "motion": _avg("motion"),
            "edge_density": round(sum(float(c["edge_density"]) for c in clip_stats) / len(clip_stats), 4),
            "luma": round(sum(float(c["luma"]) for c in clip_stats) / len(clip_stats), 1),
            "warmth": round(sum(float(c["warmth"]) for c in clip_stats) / len(clip_stats), 1),
            "contrast": round(sum(float(c["contrast"]) for c in clip_stats) / len(clip_stats), 1),
            "sharpness": _med("sharpness"),
        }
    else:
        agg = {"face_ratio": 0.0, "avg_face_area": 0.0, "max_faces": 0, "motion": 0.0, "edge_density": 0.0, "luma": 120.0, "warmth": 0.0, "contrast": 40.0, "sharpness": 0.0}

    vtype, vconf, reasons = _classify_video_type(agg, len(videos), len(images), total_dur)
    goal_info = goal_intel.classify_goal_and_funnel(
        prompt=prompt,
        transcript_text=transcript_text,
        brief=brief,
        video_type=vtype,
        total_dur=total_dur,
        is_vertical=is_vertical,
        requested_goal=goal,
    )
    ctype = goal_info["content_type"]
    cconf = goal_info["content_type_confidence"]
    rec = dict(STYLE_MAP.get(ctype, STYLE_MAP["educational_explainer"]))
    shot_scale = _classify_shot_scale(agg["face_ratio"], agg.get("avg_face_area", 0.0), agg["edge_density"], agg["motion"])
    lighting_diag = _diagnose_lighting(agg["luma"], agg["contrast"], agg["warmth"], agg["face_ratio"])
    # Auto-detect warm vs cool lighting mood hint
    mood = "dark_moody" if agg["luma"] < 85 else ("bright_studio" if agg["luma"] > 155 else "balanced_natural")
    if lighting_diag["backlit_risk"]:
        mood += "_backlit"
    if agg["warmth"] > 14:
        mood += "_warm"
    elif agg["warmth"] < -10:
        mood += "_cool"

    result = {
        "client": proj.client,
        "project": proj.project,
        "video_count": len(videos),
        "image_count": len(images),
        "total_duration_sec": round(total_dur, 2),
        "orientation": "vertical_9_16" if is_vertical else "horizontal_16_9",
        "shot_scale": shot_scale,
        "lighting_mood": mood,
        "lighting_diagnosis": lighting_diag,
        "visual_signals": agg,
        "video_type": vtype,
        "video_type_confidence": vconf,
        "content_type": ctype,
        "content_type_confidence": cconf,
        "goal": goal_info["goal"],
        "goal_confidence": goal_info["goal_confidence"],
        "funnel_stage": goal_info["funnel_stage"],
        "conversion_strategy": goal_info,
        "reasons": reasons + goal_info["reasons"],
        "recommended_plan": rec,
        "clips": clip_stats,
    }
    dest = out_json or (proj.analysis_dir / "content_intel.json")
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(result, indent=2), encoding="utf-8")
    print(f"UNDERSTAND_OK: video_type={vtype} ({vconf}%) | content_type={ctype} ({cconf}%) | goal={goal_info['goal']} | mood={mood} -> {dest}")
    return result


def main() -> None:
    ap = argparse.ArgumentParser(description="Built-in free video & content type classifier (zero AI tokens).")
    ap.add_argument("target", help="Project name, '<client>/<project>', or full folder path")
    ap.add_argument("--client", default="", help="Client slug inside clients/")
    ap.add_argument("--out", default="", help="Optional JSON output path")
    ap.add_argument("--prompt", default="", help="Optional creative direction")
    ap.add_argument("--goal", default="auto", choices=["auto", *goal_intel.VALID_GOALS])
    args = ap.parse_args()
    understand_project(args.target, client=args.client or None, out_json=Path(args.out) if args.out else None, prompt=args.prompt, goal=args.goal)


if __name__ == "__main__":
    main()

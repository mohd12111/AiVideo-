#!/usr/bin/env python3
"""
Open Video Studio v8.2.0 — Plan-First Video Understanding & Storyboard Engine.

100% local, zero AI tokens, zero browser UI.
When a raw video is added, run `ovs.py plan` FIRST to:
  1. Understand the video (resolution, FPS, orientation, face box, top-edge badge,
     lighting mood, motion energy, video type & content type).
  2. Understand speech & narrative beats (hook, problem, context, demo_steps,
     benefit, proof, offer, cta — zero fabricated claims!).
  3. Match spoken nouns to local B-roll assets inside `clients/<client>/assets/`
     (and suggest search queries for missing beats without blind auto-fetching).
  4. Build a complete editable pre-edit plan (`pre_edit_plan.json` + `PRE_EDIT_PLAN.md`)
     covering: caption styles, caption types, caption placements, B-roll plan,
     camera motion & focus, transitions, animations & motion elements, color/LUT,
     audio/LUFS/music/SFX, pacing, and export settings.
  5. Generate a shot-by-shot visual Storyboard (`STORYBOARD.md`, annotated
     `STORYBOARD_FRAMES.jpg` contact sheet, and per-beat frames in `storyboard_frames/`).
  6. Let the user or AI agent review, tweak via flags or JSON, approve (`--approve`),
     and hand directly to `ovs.py blueprint` (Expert HyperFrames Mode) or
     `ovs.py produce` (Fast Rough-Cut Mode).

Usage:
  python ovs.py plan --video clients/acme/01_raw_uploads/ep01/raw.mp4 --prompt "Clean tech explainer"
  python ovs.py plan --show clients/acme/02_auto_workspace/analysis_and_scripts/ep01/pre_edit_plan.json
  python ovs.py plan --plan <pre_edit_plan.json> --caption glass_pill --focus top_badge_locked --approve
  python ovs.py plan --approve <pre_edit_plan.json>
"""
from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src"
LUTS_DIR = ROOT / "assets" / "luts"
_NO_WIN = 0x08000000 if os.name == "nt" else 0

sys.path.insert(0, str(SRC / "core"))
sys.path.insert(0, str(SRC / "planning"))
sys.path.insert(0, str(SRC / "qc"))
sys.path.insert(0, str(SRC / "graphics"))
sys.path.insert(0, str(SRC / "agency"))
sys.path.insert(0, str(SRC / "audio"))

import bilingual_captions  # noqa: E402
import creative_presets  # noqa: E402
import director  # noqa: E402
import editorial_cuts  # noqa: E402
import finishing_qc  # noqa: E402
import goal_intel  # noqa: E402
import human_realism  # noqa: E402
from paths import resolve_project  # noqa: E402
import retention_editor  # noqa: E402
import script_intel  # noqa: E402
import shoot_assembler  # noqa: E402
import smart_tracker  # noqa: E402
import sound_designer  # noqa: E402
import taste_memory  # noqa: E402

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}
IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp"}
MEDIA_EXTS = VIDEO_EXTS | IMAGE_EXTS

# Mapping from FFmpeg xfade presets to HyperFrames optical overlay kinds
_XFADE_TO_OPTICAL: dict[str, str] = {
    "none": "none",
    "hard_cut": "none",
    "whip_left": "sweep",
    "whip_right": "sweep",
    "whip_up": "sweep",
    "whip_down": "sweep",
    "slide_left": "shutter",
    "slide_right": "shutter",
    "squeeze_h": "shutter",
    "diag_wipe": "shutter",
    "hl_wind": "sweep",
    "zoom_in": "flash",
    "film_burn": "leak",
    "luma_fade": "vignette_dip",
    "dissolve": "vignette_dip",
    "circle_open": "vignette_dip",
    "radial_wipe": "shutter",
    "pixelize": "flash",
}

_CAPTION_STYLE_TO_BESPOKE_MODE: dict[str, str] = {
    "hormozi_pop": "mode-pop",
    "beast_bold": "mode-pop",
    "reel_bounce": "mode-pop",
    "bold_creator": "mode-pop",
    "glass_pill": "mode-glass",
    "karaoke_highlight": "mode-glass",
    "editorial_frameless": "mode-editorial",
    "two_tone_editorial": "mode-editorial",
    "cinema_subtitle": "mode-editorial",
    "typewriter_doc": "mode-underline",
    "minimal_mono": "mode-underline",
    "split_accent": "mode-underline",
    "stacked_punch": "mode-stack",
    "outline_ghost": "mode-badge",
    "neon_glow": "mode-badge",
}

_CAPTION_TYPE_MAX_WORDS: dict[str, int] = {
    "word_pop": 3,
    "karaoke_sweep": 4,
    "phrase_block": 5,
    "line_subtitle": 9,
    "kinetic_stack": 3,
    "dual_highlight": 4,
}

_ANIMATION_EASES: dict[str, str] = {
    p["id"]: p["ease"] for p in creative_presets.ANIMATION_PRESETS if "ease" in p
}

_ROLE_LABELS: dict[str, str] = {
    "hook": "Opening Hook",
    "problem": "Problem / Pain",
    "context": "Context / Setup",
    "demo_steps": "Demo / Steps",
    "benefit": "Key Benefit",
    "proof": "Proof / Spec",
    "offer": "Offer / Value",
    "cta": "Closing CTA",
}

_ROLE_CAMERA_DESC: dict[str, str] = {
    "snap_hook_zoom": "Fast snap push-in (100% -> 110% -> settle)",
    "punch_zoom": "Snappy punch zoom on key phrase (100% -> 108%)",
    "ken_burns_push": "Smooth eased push-in toward focal point",
    "handheld_doc": "Subtle organic handheld breathing motion",
    "orbit_drift": "Smooth lateral parallax drift across frame",
    "calm_tripod": "Locked tripod — zero crop, max native sharpness",
}

_FOCUS_LABELS: dict[str, str] = {p["id"]: p["label"] for p in creative_presets.FOCUS_MODES}
_SHOT_SIZES: dict[str, str] = {
    "hook": "MCU -> Tight Hook",
    "problem": "MS (Medium)",
    "context": "MS (Balanced)",
    "demo_steps": "MS / Insert",
    "benefit": "MCU (Closer)",
    "proof": "MCU / Stat Card",
    "offer": "MS / Offer Frame",
    "cta": "MS Wide -> End Card",
}


# ---------------------------------------------------------------------------
# Path & Brand Helpers
# ---------------------------------------------------------------------------
def _infer_client_episode(video_path: Path) -> tuple[str, str]:
    try:
        rel = video_path.resolve().relative_to((ROOT / "clients").resolve())
        parts = rel.parts
        client = parts[0] if parts else "default_client"
        if len(parts) >= 4 and parts[1] in ("01_raw_uploads", "03_final_deliveries"):
            return client, parts[2]
        if len(parts) >= 5 and parts[1] == "02_auto_workspace":
            return client, parts[3]
        return client, video_path.parent.name
    except Exception:
        return "default_client", video_path.parent.name or "episode_01"


def _readable_hex(hx: str, fallback: str = "#f5c96a") -> str:
    h = (hx or "").strip().lstrip("#")
    if len(h) != 6:
        return fallback
    try:
        r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    except ValueError:
        return fallback
    lum = (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255.0
    if lum < 0.45:
        mix = min(0.55, (0.52 - lum) * 1.15)
        r = int(round(r + (255 - r) * mix))
        g = int(round(g + (255 - g) * mix))
        b = int(round(b + (255 - b) * mix))
    return f"#{r:02x}{g:02x}{b:02x}"


def _extract_headline(text: str, fallback: str = "Key Point") -> tuple[str, str]:
    """Extract a concise beat title & real numeric callout strictly from spoken words."""
    clean = re.sub(r"\s+", " ", (text or "").strip())
    if not clean:
        return fallback, ""
    num_m = script_intel.NUMBER_RE.search(clean)
    callout = num_m.group(0).strip() if (num_m and any(c.isdigit() for c in num_m.group(0))) else ""
    words = [w.strip(",.;:!?\"'()") for w in clean.split() if w.strip(",.;:!?\"'()")]
    title = " ".join(words[:5]).strip()
    if len(title) > 36:
        title = title[:33].rstrip() + "..."
    return (title or fallback), callout


def _safe_load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _detect_top_edge_badge(video_path: Path, sample_sec: float = 1.5) -> bool:
    try:
        import cv2
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            return False
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
        cap.set(cv2.CAP_PROP_POS_FRAMES, max(0, int(sample_sec * fps)))
        ok, frame = cap.read()
        cap.release()
        if not ok or frame is None:
            return False
        h, w = frame.shape[:2]
        band = frame[0 : max(8, int(h * 0.075)), int(w * 0.15) : int(w * 0.85)]
        gray = cv2.cvtColor(band, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, 80, 180)
        return float((gray > 225).mean()) > 0.22 and float((edges > 0).mean()) > 0.025
    except Exception:
        return False


def _detect_face_box(video_path: Path, sample_sec: float = 1.5) -> dict[str, float] | None:
    try:
        import spatial_captions
        return spatial_captions.detect_face_box_norm(video_path, sample_sec)
    except Exception:
        return None


def _probe_video_safe(video_path: Path) -> dict[str, Any]:
    meta: dict[str, Any] = {
        "width": 1080,
        "height": 1920,
        "fps": 30.0,
        "duration_sec": 0.0,
        "has_audio": True,
        "probed": False,
    }
    if not video_path.exists() or not shutil.which("ffprobe"):
        return meta
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(video_path)],
            capture_output=True, text=True, check=True, creationflags=_NO_WIN,
        )
        d = json.loads(r.stdout)
        vs = next((s for s in d.get("streams", []) if s.get("codec_type") == "video"), {})
        aus = next((s for s in d.get("streams", []) if s.get("codec_type") == "audio"), None)
        num, den = (str(vs.get("r_frame_rate") or "30/1") + "/1").split("/")[:2]
        fps = round(float(num) / max(1.0, float(den)), 2)
        dur = float((d.get("format") or {}).get("duration") or vs.get("duration") or 0.0)
        w = int(vs.get("width") or 1080)
        h = int(vs.get("height") or 1920)
        return {
            "width": w,
            "height": h,
            "fps": fps,
            "duration_sec": round(dur, 2),
            "has_audio": aus is not None,
            "probed": True,
        }
    except Exception:
        return meta


def _understand_video(video_path: Path, brief: dict[str, Any]) -> dict[str, Any]:
    """Run local zero-token video analysis (gracefully falls back when cv2/ffprobe are absent)."""
    meta = _probe_video_safe(video_path)
    src_w, src_h = meta["width"], meta["height"]
    if src_h > src_w:
        orientation, aspect = "vertical_9_16", "9:16"
    elif abs(src_h - src_w) < 120:
        orientation, aspect = "square_1_1", "1:1"
    else:
        orientation, aspect = "horizontal_16_9", "16:9"

    visual_signals: dict[str, Any] = {
        "face_ratio": 0.0,
        "max_faces": 0,
        "motion": 0.0,
        "edge_density": 0.0,
        "luma": 120.0,
        "warmth": 0.0,
        "contrast": 40.0,
        "sharpness": 0.0,
    }
    video_type = "talking_head"
    video_conf = 50
    content_type = "educational_explainer"
    content_conf = 55
    lighting_mood = "balanced_natural"
    reasons: list[str] = []
    rec_style: dict[str, Any] = {}
    protect_top = False
    face_box: dict[str, float] | None = None
    cv2_used = False

    if video_path.exists():
        protect_top = _detect_top_edge_badge(video_path, min(1.5, max(0.3, meta["duration_sec"] * 0.2)))
        face_box = _detect_face_box(video_path, min(1.5, max(0.3, meta["duration_sec"] * 0.25)))
        try:
            import content_intel
            if meta["probed"]:
                vis = content_intel._analyze_clip_visuals(video_path)
                visual_signals.update(vis)
                cv2_used = True
                video_type, video_conf, reasons = content_intel._classify_video_type(
                    visual_signals, 1, 0, meta["duration_sec"]
                )
                content_type, content_conf = content_intel._classify_content_type(
                    video_type, brief, meta["duration_sec"], src_h >= src_w
                )
                rec_style = dict(content_intel.STYLE_MAP.get(content_type, content_intel.STYLE_MAP["educational_explainer"]))
                luma = float(visual_signals.get("luma") or 120.0)
                warmth = float(visual_signals.get("warmth") or 0.0)
                lighting_mood = "dark_moody" if luma < 85 else ("bright_studio" if luma > 155 else "balanced_natural")
                if warmth > 14:
                    lighting_mood += "_warm"
                elif warmth < -10:
                    lighting_mood += "_cool"
        except Exception:
            pass

    if not cv2_used:
        reasons.append("Lightweight probe mode (OpenCV/ffprobe not active) — using transcript/brief cues & safe defaults.")
        try:
            # Classify content type heuristically from brief text when available
            text = " ".join(str(brief.get(k, "")) for k in ("business_type", "hook_a", "key_benefit", "offer", "cta", "title", "goal")).lower()
            if any(w in text for w in ("off", "discount", "sale", "offer", "price", "buy", "%")):
                content_type, content_conf = "converting_ad_offer", 78
            elif any(w in text for w in ("how to", "step", "tutorial", "guide")):
                content_type, content_conf = "how_to_tutorial", 75
            elif any(w in text for w in ("review", "testimonial", "customer")):
                content_type, content_conf = "testimonial_proof", 74
            elif any(w in text for w in ("launch", "new", "introducing")):
                content_type, content_conf = "announcement_launch", 74
        except Exception:
            pass

    return {
        "source_path": str(video_path.resolve()) if video_path.exists() else str(video_path),
        "filename": video_path.name,
        **meta,
        "orientation": orientation,
        "aspect": aspect,
        "resolution_label": f"{src_w}x{src_h}",
        "is_4k": max(src_w, src_h) >= 2160,
        "cv2_analyzed": cv2_used,
        "video_type": video_type,
        "video_type_confidence": video_conf,
        "content_type": content_type,
        "content_type_confidence": content_conf,
        "lighting_mood": lighting_mood,
        "visual_signals": visual_signals,
        "face_box": face_box,
        "protect_top_badge": protect_top,
        "reasons": reasons,
        "style_recommendation": rec_style,
    }


def _load_segments_and_words(
    video_path: Path,
    analysis_dir: Path,
    raw_dir: Path,
    *,
    brand_name: str = "",
    biz_summary: str = "",
    glossary: dict[str, str] | None = None,
    allow_transcribe: bool = True,
) -> tuple[list[dict[str, Any]], str, str]:
    """Load cached transcript.json, run Whisper if available, or fall back to script.txt."""
    t_candidates = [
        analysis_dir / "transcript.json",
        video_path.with_suffix(".transcript.json"),
        raw_dir / "transcript.json",
    ]
    t_path = next((p for p in t_candidates if p.exists()), None)

    if t_path is None and allow_transcribe and video_path.exists() and shutil.which("ffmpeg"):
        try:
            import scene_builder
            wh_prompt = " ".join(x for x in [brand_name, biz_summary[:140]] if x).strip()
            segs, tr_json = scene_builder._load_or_transcribe_script(
                video_path, analysis_dir, analysis_dir, initial_prompt=wh_prompt
            )
            if segs:
                if brand_name:
                    segs = scene_builder.fix_transcript_brand_spelling(segs, brand_name, glossary or {})
                return segs, "whisper_transcribed", str(tr_json or "")
        except Exception:
            pass

    if t_path is not None:
        data = _safe_load_json(t_path)
        segs = []
        for s in data.get("segments") or []:
            txt = str(s.get("text") or "").strip()
            if txt:
                segs.append({
                    "start": round(float(s.get("start") or 0.0), 2),
                    "end": round(float(s.get("end") or 0.0), 2),
                    "text": txt,
                    "words": list(s.get("words") or []),
                })
        if segs:
            return segs, f"transcript_cache:{t_path.name}", str(t_path.resolve())

    script_p = raw_dir / "script.txt"
    if script_p.exists():
        segs = script_intel._load_segments_from_script(script_p.read_text(encoding="utf-8-sig"))
        if segs:
            return segs, "script_txt", str(script_p.resolve())

    return [], "none", ""


def _build_beats_from_segments(segs: list[dict[str, Any]], total_dur: float) -> list[dict[str, Any]]:
    """Group segments into tight editorial beats (target ~3.5-9.0s each)."""
    dur = max(1.0, float(total_dur or (segs[-1]["end"] if segs else 15.0)))
    if not segs:
        n = max(2, min(6, int(round(dur / 5.0))))
        step = dur / n
        roles = ["hook"] + (["context"] if n >= 3 else []) + ["demo_steps"] * max(0, n - 3) + ["cta"]
        return [
            {
                "index": i + 1,
                "start": round(i * step, 2),
                "end": round(min(dur, (i + 1) * step), 2),
                "text": "",
                "role": roles[i] if i < len(roles) else "context",
                "words": 0,
            }
            for i in range(n)
        ]

    merged: list[dict[str, Any]] = []
    for seg in segs:
        txt = str(seg.get("text") or "").strip()
        st = max(0.0, round(float(seg.get("start") or 0.0), 2))
        en = min(dur, round(float(seg.get("end") or st + 2.5), 2))
        if not txt or en - st < 0.25:
            continue
        if merged and (merged[-1]["end"] - merged[-1]["start"] < 3.6 or en - st < 2.2) and (en - merged[-1]["start"] < 9.5):
            merged[-1]["end"] = en
            merged[-1]["text"] = (merged[-1]["text"] + " " + txt).strip()
        else:
            merged.append({"start": st, "end": en, "text": txt})

    if not merged:
        return _build_beats_from_segments([], dur)

    merged[0]["start"] = 0.0
    merged[-1]["end"] = round(dur, 2)
    out = []
    for i, b in enumerate(merged):
        role = script_intel._classify_beat(b["text"], i, len(merged))
        out.append({
            "index": i + 1,
            "start": round(b["start"], 2),
            "end": round(b["end"], 2),
            "text": b["text"],
            "role": role,
            "words": len(b["text"].split()),
        })
    return out


def _scan_local_broll(assets_dir: Path | None, raw_dir: Path | None, source_video: Path) -> list[Path]:
    """Discover local image/video B-roll assets inside client assets/ & raw folder."""
    seen: set[Path] = set()
    hits: list[Path] = []
    src_res = source_video.resolve() if source_video.exists() else None
    for root in (assets_dir, raw_dir):
        if not root or not root.exists():
            continue
        for f in sorted(root.rglob("*")):
            if not f.is_file() or f.suffix.lower() not in MEDIA_EXTS:
                continue
            rp = f.resolve()
            if src_res and rp == src_res:
                continue
            if "logos" in {p.lower() for p in f.parts}:
                continue
            if rp not in seen:
                seen.add(rp)
                hits.append(f)
    return hits


def _match_broll_asset(beat_text: str, candidates: list[Path], already_used: set[Path]) -> tuple[Path | None, str]:
    asset, score, reason = shoot_assembler.semantic_match_broll(beat_text, candidates, already_used)
    if asset is not None:
        return asset, f"{reason} (score={score})"
    return None, ""


def _suggest_broll_query(beat_text: str, role: str) -> str:
    words = [
        w.lower() for w in re.findall(r"[a-zA-Z]{4,}", beat_text or "")
        if w.lower() not in script_intel.STOP_WORDS
    ]
    if not words:
        return ""
    # Return top 2-3 unique content keywords as a human-reviewable search suggestion
    seen: list[str] = []
    for w in words:
        if w not in seen:
            seen.append(w)
        if len(seen) >= 3:
            break
    if role == "hook":
        return f"{' '.join(seen)} close-up"
    return " ".join(seen)


def _pick_caption_type(content_type: str, wpm: float, prompt: str, requested: str) -> str:
    req = (requested or "auto").strip().lower()
    valid = {x["id"] for x in creative_presets.CAPTION_TYPES if x["id"] != "auto"}
    if req in valid:
        return req
    pl = (prompt or "").lower()
    if any(k in pl for k in ("karaoke", "sing along")):
        return "karaoke_sweep"
    if any(k in pl for k in ("subtitle", "classic line", "netflix", "documentary")):
        return "line_subtitle"
    if any(k in pl for k in ("stack", "vertical punch")):
        return "kinetic_stack"
    if any(k in pl for k in ("dual color", "two-tone", "keyword emphasis")):
        return "dual_highlight"
    if wpm >= 175 or content_type in ("converting_ad_offer", "local_business_promo", "announcement_launch"):
        return "word_pop"
    if content_type in ("brand_film_story", "mini_documentary"):
        return "line_subtitle"
    return "phrase_block"


def _pick_animation_preset(content_type: str, prompt: str, requested: str) -> str:
    req = (requested or "auto").strip().lower()
    valid = {x["id"] for x in creative_presets.ANIMATION_PRESETS if x["id"] != "auto"}
    if req in valid:
        return req
    pl = (prompt or "").lower()
    if any(k in pl for k in ("spring", "bouncy", "hormozi", "mrbeast", "beast", "viral", "high energy")):
        return "spring_pop"
    if any(k in pl for k in ("luxury", "editorial", "cinema", "netflix", "documentary", "calm")):
        return "smooth_editorial"
    if any(k in pl for k in ("tech", "saas", "industrial", "engineering", "b2b", "slide")):
        return "slide_snap"
    if any(k in pl for k in ("minimal", "subtle", "clean fade")):
        return "minimal_fade"
    if content_type in ("converting_ad_offer", "announcement_launch", "local_business_promo"):
        return "spring_pop"
    if content_type in ("brand_film_story", "mini_documentary"):
        return "smooth_editorial"
    if content_type in ("how_to_tutorial", "educational_explainer"):
        return "slide_snap"
    return "smooth_editorial"


def _resolve_focus(
    intel: dict[str, Any],
    requested: str,
) -> tuple[str, dict[str, float], str]:
    req = (requested or "auto").strip().lower()
    face_box = intel.get("face_box")
    protect_top = bool(intel.get("protect_top_badge"))
    cx = float(face_box["cx"]) if isinstance(face_box, dict) and "cx" in face_box else 0.50
    fy = float(face_box["y"]) if isinstance(face_box, dict) and "y" in face_box else 0.36

    if req == "auto":
        if protect_top:
            mode = "top_badge_locked"
        elif face_box:
            mode = "face_eyes"
        else:
            mode = "product_center"
    else:
        valid = {x["id"] for x in creative_presets.FOCUS_MODES if x["id"] != "auto"}
        mode = req if req in valid else "product_center"

    if mode == "top_badge_locked":
        return mode, {"x": round(cx, 3), "y": 0.0}, "Top badge protected — zoom anchored at y=0%."
    if mode == "face_eyes":
        return mode, {"x": round(cx, 3), "y": round(min(0.65, max(0.18, fy)), 3)}, "YuNet speaker eye-line anchor."
    if mode == "rule_of_thirds_left":
        return mode, {"x": 0.33, "y": round(fy, 3)}, "Subject weighted left for right-side callouts."
    if mode == "rule_of_thirds_right":
        return mode, {"x": 0.67, "y": round(fy, 3)}, "Subject weighted right for left-side callouts."
    if mode == "wide_full_frame":
        return mode, {"x": 0.50, "y": 0.50}, "Full frame preserved (no focal crop)."
    return mode, {"x": 0.50, "y": 0.48}, "Centered focal anchor for product/demo."


def _pick_broll_layout(role: str, asset: Path | None, face_present: bool, requested: str) -> str:
    req = (requested or "auto").strip().lower()
    if req == "none":
        return "none"
    valid = {x["id"] for x in creative_presets.BROLL_LAYOUTS if x["id"] not in ("auto", "none")}
    if req in valid:
        return req
    if not asset:
        return "none"
    if role == "proof" or (asset.suffix.lower() in IMAGE_EXTS and face_present):
        return "framed_card"
    if role == "demo_steps" and face_present:
        return "split_screen"
    return "full_cutaway"


def _compute_elements_for_beat(beat: dict[str, Any], total_beats: int, has_broll: bool, real_nums: list[str]) -> list[str]:
    role = beat["role"]
    idx = beat["index"]
    els: list[str] = []
    if idx == 1:
        els.append("hero_title_card")
    elif role == "proof" and real_nums:
        els.append("stat_counter")
    elif role == "offer":
        els.append("price_anchor")
    elif role == "demo_steps":
        els.append("step_tracker")
    elif role == "cta" or idx == total_beats:
        els.append("cta_endcard")
    else:
        els.append("chapter_pill")
    if has_broll:
        els.append("broll_overlay")
    return els


# ---------------------------------------------------------------------------
# Storyboard Frame Extraction & Visual Contact Sheet
# ---------------------------------------------------------------------------
def _draw_storyboard_contact_sheet_cv2(
    video_path: Path,
    storyboard: list[dict[str, Any]],
    out_dir: Path,
    aspect: str,
    protect_top: bool,
) -> tuple[Path | None, list[dict[str, Any]]]:
    import cv2
    import numpy as np

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        return None, storyboard
    total_frames = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
    fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
    vw = max(1, int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)))
    vh = max(1, int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
    is_vert = vh > vw
    tile_w = 340 if is_vert else 460
    tile_h = max(210, min(520, int(tile_w * vh / vw)))

    frames_dir = out_dir / "storyboard_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    tiles: list[np.ndarray] = []

    for item in storyboard:
        ts = float(item["storyboard_frame"]["timestamp_sec"])
        fidx = min(total_frames - 1, max(0, int(round(ts * fps))))
        cap.set(cv2.CAP_PROP_POS_FRAMES, fidx)
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        tile = cv2.resize(frame, (tile_w, tile_h), interpolation=cv2.INTER_AREA)

        # Draw subtle top-badge protection bar if detected
        if protect_top:
            bh = max(12, int(tile_h * 0.075))
            cv2.rectangle(tile, (0, 0), (tile_w, bh), (40, 180, 255), 2)

        # Draw focus anchor crosshair
        anc = item["camera"]["focus_anchor"]
        fx = int(round(max(0.05, min(0.95, float(anc["x"]))) * tile_w))
        fy = int(round(max(0.06, min(0.90, float(anc["y"]))) * tile_h))
        cv2.circle(tile, (fx, fy), 12, (80, 230, 170), 2, cv2.LINE_AA)
        cv2.line(tile, (fx - 18, fy), (fx + 18, fy), (80, 230, 170), 1, cv2.LINE_AA)
        cv2.line(tile, (fx, fy - 18), (fx, fy + 18), (80, 230, 170), 1, cv2.LINE_AA)

        # Draw caption safe-zone guide rectangle
        cap_y = int(tile_h * (0.71 if is_vert else 0.80))
        cap_h = int(tile_h * 0.12)
        cv2.rectangle(tile, (int(tile_w * 0.08), cap_y), (int(tile_w * 0.92), min(tile_h - 6, cap_y + cap_h)), (245, 201, 106), 1)

        # Header & footer overlays
        cv2.rectangle(tile, (0, 0), (tile_w, 34), (10, 14, 22), -1)
        hdr = f"{item['id']} | {item['start']:.1f}-{item['end']:.1f}s | {item['role'].upper()}"
        cv2.putText(tile, hdr[:36], (8, 22), cv2.FONT_HERSHEY_SIMPLEX, 0.48, (255, 255, 255), 1, cv2.LINE_AA)

        cv2.rectangle(tile, (0, tile_h - 48), (tile_w, tile_h), (10, 14, 22), -1)
        l1 = f"CAM: {item['camera']['style']} | TX: {item['transition_in']['xfade']}"
        l2 = f"CAP: {item['captions']['style']} ({item['captions']['type']})"
        cv2.putText(tile, l1[:42], (8, tile_h - 28), cv2.FONT_HERSHEY_SIMPLEX, 0.40, (120, 240, 180), 1, cv2.LINE_AA)
        cv2.putText(tile, l2[:42], (8, tile_h - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.40, (245, 201, 106), 1, cv2.LINE_AA)

        out_f = frames_dir / f"{item['id']}.jpg"
        cv2.imwrite(str(out_f), tile, [int(cv2.IMWRITE_JPEG_QUALITY), 86])
        item["storyboard_frame"]["frame_image"] = str(out_f.resolve())
        tiles.append(tile)

    cap.release()
    if not tiles:
        return None, storyboard

    cols = 2 if len(tiles) <= 4 else 3
    rows = int(math.ceil(len(tiles) / cols))
    pad = 12
    canvas = np.full((rows * (tile_h + pad) + pad, cols * (tile_w + pad) + pad, 3), 16, dtype=np.uint8)
    for i, t in enumerate(tiles):
        r, c = divmod(i, cols)
        y0 = pad + r * (tile_h + pad)
        x0 = pad + c * (tile_w + pad)
        canvas[y0 : y0 + tile_h, x0 : x0 + tile_w] = t

    sheet_path = out_dir / "STORYBOARD_FRAMES.jpg"
    cv2.imwrite(str(sheet_path), canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 86])
    return sheet_path if sheet_path.exists() else None, storyboard


def _draw_storyboard_contact_sheet_pil(
    storyboard: list[dict[str, Any]],
    out_dir: Path,
    aspect: str,
) -> tuple[Path | None, list[dict[str, Any]]]:
    """Fallback visual storyboard cards when OpenCV/video frames aren't available."""
    try:
        from PIL import Image, ImageDraw
    except Exception:
        return None, storyboard

    is_vert = aspect == "9:16"
    tile_w, tile_h = (320, 440) if is_vert else (440, 270)
    frames_dir = out_dir / "storyboard_frames"
    frames_dir.mkdir(parents=True, exist_ok=True)
    tiles = []

    for item in storyboard:
        im = Image.new("RGB", (tile_w, tile_h), (18, 24, 36))
        dr = ImageDraw.Draw(im)
        dr.rectangle((0, 0, tile_w, 34), fill=(11, 15, 24))
        dr.text((10, 10), f"{item['id']} | {item['start']:.1f}-{item['end']:.1f}s | {item['role'].upper()}", fill=(255, 255, 255))
        # Focus target reticle
        anc = item["camera"]["focus_anchor"]
        fx = int(round(max(0.1, min(0.9, float(anc["x"]))) * tile_w))
        fy = int(round(max(0.18, min(0.70, float(anc["y"]))) * tile_h))
        dr.ellipse((fx - 18, fy - 18, fx + 18, fy + 18), outline=(92, 224, 168), width=2)
        dr.line((fx - 26, fy, fx + 26, fy), fill=(92, 224, 168), width=1)
        dr.line((fx, fy - 26, fx, fy + 26), fill=(92, 224, 168), width=1)
        # Caption safe zone
        cap_y = int(tile_h * 0.72)
        dr.rectangle((22, cap_y, tile_w - 22, cap_y + 42), outline=(245, 201, 106), width=1)
        dr.text((28, cap_y + 13), f"{item['captions']['style']} / {item['captions']['type']}", fill=(245, 201, 106))
        # Meta lines
        dr.text((14, 48), item["title"][:36], fill=(230, 236, 245))
        dr.text((14, 70), f"CAM: {item['camera']['style']}", fill=(130, 220, 255))
        dr.text((14, 90), f"FOCUS: {item['camera']['focus_mode']}", fill=(92, 224, 168))
        dr.text((14, 110), f"TX: {item['transition_in']['xfade']} ({item['transition_in']['optical_kind']})", fill=(210, 180, 255))
        dr.text((14, 130), f"ANIM: {item['animation']['preset']}", fill=(255, 210, 130))
        b_lbl = item["broll"]["asset_name"] or (f"suggest: {item['broll']['search_query_suggestion']}" if item["broll"]["search_query_suggestion"] else "A-roll only")
        dr.text((14, tile_h - 32), f"B-ROLL: {b_lbl[:34]}", fill=(190, 205, 225))
        out_f = frames_dir / f"{item['id']}.jpg"
        im.save(out_f, quality=88)
        item["storyboard_frame"]["frame_image"] = str(out_f.resolve())
        tiles.append(im)

    cols = 2 if len(tiles) <= 4 else 3
    rows = int(math.ceil(len(tiles) / cols))
    pad = 12
    canvas = Image.new("RGB", (cols * (tile_w + pad) + pad, rows * (tile_h + pad) + pad), (12, 15, 22))
    for i, t in enumerate(tiles):
        r, c = divmod(i, cols)
        canvas.paste(t, (pad + c * (tile_w + pad), pad + r * (tile_h + pad)))
    sheet_path = out_dir / "STORYBOARD_FRAMES.jpg"
    canvas.save(sheet_path, quality=88)
    return sheet_path if sheet_path.exists() else None, storyboard


def build_storyboard_sheet(
    video_path: Path,
    storyboard: list[dict[str, Any]],
    out_dir: Path,
    aspect: str,
    protect_top: bool,
) -> Path | None:
    if video_path.exists():
        try:
            sheet, _ = _draw_storyboard_contact_sheet_cv2(video_path, storyboard, out_dir, aspect, protect_top)
            if sheet:
                return sheet
        except Exception:
            pass
    sheet, _ = _draw_storyboard_contact_sheet_pil(storyboard, out_dir, aspect)
    return sheet


# ---------------------------------------------------------------------------
# Markdown Renderers (PRE_EDIT_PLAN.md + STORYBOARD.md)
# ---------------------------------------------------------------------------
def _render_plan_markdown(plan: dict[str, Any]) -> str:
    und = plan["understanding"]
    st = plan["settings"]
    caps = st["captions"]
    cam = st["camera_and_focus"]
    broll = st["broll"]
    tx = st["transitions"]
    anim = st["animations"]
    col = st["color_and_clarity"]
    aud = st["audio"]
    exp = st["pacing_and_export"]
    sa = plan["script_analysis"]

    lines = [
        f"# Pre-Edit Plan — {plan['title']} (`{plan['status'].upper()}` · `v{plan['plan_version']}`)",
        "",
        f"> **Plan-First Gate:** Review or edit the settings below (or edit `pre_edit_plan.json` directly), "
        f"inspect `STORYBOARD.md` / `STORYBOARD_FRAMES.jpg`, then approve & render.",
        "",
        "## 1. Raw Video Understanding",
        f"- **Source:** `{und['filename']}` (`{und['resolution_label']}` @ `{und['fps']} fps`, `{und['duration_sec']}s`, `{und['aspect']}`)",
        f"- **Detected Type:** `{und['video_type']}` ({und['video_type_confidence']}%) · **Content Type:** `{und['content_type']}` ({und['content_type_confidence']}%)",
        f"- **Lighting Mood:** `{und['lighting_mood']}` · **Face Box:** `{json.dumps(und['face_box']) if und['face_box'] else 'none detected'}` · **Top Badge Protected:** `{und['protect_top_badge']}`",
        f"- **Transcript Source:** `{sa['source']}` · **Words:** `{sa['total_words']}` · **Pace:** `{sa['speaking_wpm']} WPM` · **Beats:** `{len(plan['storyboard'])}`",
        f"- **Keywords:** {', '.join(f'`{k}`' for k in sa['keywords']) or '(none)'}",
        f"- **Real Numbers (Zero Fabricated Claims):** {', '.join(f'`{n}`' for n in sa['extracted_real_numbers']) or '(none)'}",
        "",
        "### Script & Retention Alerts",
    ]
    lines += [f"- {a}" for a in sa["alerts"]] if sa["alerts"] else ["- All pacing, hook & CTA checks passed."]
    lines += [
        "",
        "## 2. Planned Creative Settings",
        "| Department | Setting | Value |",
        "| --- | --- | --- |",
        f"| **Captions** | Style | `{caps['style']}` (cohesive=`{caps['cohesive_family']}`) |",
        f"| **Captions** | Type | `{caps['type']}` (max `{caps['max_words']}` words/burst) |",
        f"| **Captions** | Placement | `{caps['placement']}` (bottom safe margin `{caps['safe_margin_bottom_pct']}%`) |",
        f"| **B-Roll** | Default Layout | `{broll['default_layout']}` (matched `{broll['matched_count']}` local clip(s), auto-stock=`{broll['auto_fetch_stock']}`) |",
        f"| **Camera & Focus** | Camera Motion | `{cam['default_style']}` (max zoom `{cam['max_zoom']}x`, drift=`{cam['parallax_drift']}`) |",
        f"| **Camera & Focus** | Focus Mode | `{cam['focus_mode']}` -> anchor `({cam['focus_anchor']['x']}, {cam['focus_anchor']['y']})` |",
        f"| **Transitions** | Default Cut | `{tx['default_style']}` (`{tx['duration_sec']}s`, optical overlays=`{tx['optical_overlay_enabled']}`) |",
        f"| **Animations** | Preset & Ease | `{anim['default_preset']}` (`{anim['ease']}`) |",
        f"| **Animations** | Elements | hero=`{anim['hero_title_card']}`, chapters=`{anim['chapter_pills']}`, progress_bar=`{anim['progress_bar']}`, endcard=`{anim['endcard']}` |",
        f"| **Color & Clarity** | Grade & Lighting | LUT `{col['lut']}`, lighting `{col.get('lighting_preset', 'daylight_commercial')}`, clarity `{col['clarity']}`, auto-exposure `{col['auto_exposure']}`, grain `{col['grain']}` |",
        f"| **Audio** | Voice & Mix | RNNoise `{aud['voice_repair_rnnoise']}`, preset `{aud['voice_preset']}`, duck `{aud['duck_preset']}`, gap `-{aud['music_gap_db']} dB`, target `{aud['target_lufs']} LUFS` |",
        f"| **Audio** | Music & SFX | music `{aud['music_mode']}` (`{aud['music_track'] or 'auto'}`), SFX `{aud['sfx_enabled']}` (`{aud['sfx_density']}`) |",
        f"| **Export** | Engine & Output | `{st['engine']}` · `{exp['resolution']}` · `{exp['fps']} fps` · endcard `{exp['endcard_sec']}s` (`{exp['endcard_cta']}`) |",
        "",
    ]
    rat = plan.get("suitability_rationale") or {}
    if rat:
        lines += ["### Why These Settings Suit This Video"]
        for k, v in rat.items():
            lines.append(f"- **{k.replace('_', ' ').title()}:** {v}")
        lines.append("")
    conv = plan.get("conversion_strategy") or {}
    if conv:
        lines += [
            "### Conversion Strategy & Goal Alignment",
            f"- **Goal:** `{conv.get('goal')}` ({conv.get('goal_confidence', 0)}%) · **Funnel Stage:** `{conv.get('funnel_stage')}` · **Content Type:** `{conv.get('content_type')}`",
            f"- **Primary Metric:** {conv.get('primary_metric', '-')}",
            f"- **Hook Formula:** {conv.get('hook_formula', '-')}",
            f"- **Beat Structure:** {' → '.join(conv.get('beat_structure') or [])}",
        ]
        if conv.get("ab_hooks_recommended"):
            hv = conv.get("hook_variants") or {}
            lines.append(f"- **Hook A:** {hv.get('hook_a', '-')}")
            lines.append(f"- **Hook B:** {hv.get('hook_b', '-')}")
        for ca in conv.get("conversion_alerts") or []:
            lines.append(f"- **Alert:** {ca}")
        lines.append("")
    lines += [
        "## 3. Storyboard Preview",
        f"- **Shot Sheet:** [STORYBOARD.md](STORYBOARD.md)",
        f"- **Visual Contact Sheet:** `{Path(plan['artifacts']['storyboard_sheet']).name if plan['artifacts'].get('storyboard_sheet') else 'not generated'}`",
        "",
        "| Beat | Time | Role | Spoken Summary | Caption | B-Roll | Camera & Focus | Transition | Animation |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- |",
    ]
    for b in plan["storyboard"]:
        spk = (b["spoken_text"] or b["title"])[:48].replace("|", "/")
        br = b["broll"]["asset_name"] or (f"? {b['broll']['search_query_suggestion']}" if b["broll"]["search_query_suggestion"] else "-")
        lines.append(
            f"| `{b['id']}` | {b['start']:.1f}–{b['end']:.1f}s | `{b['role']}` | {spk} | "
            f"`{b['captions']['style']}` / `{b['captions']['type']}` / `{b['captions']['placement']}` | "
            f"{br} | `{b['camera']['style']}` ({b['camera']['focus_mode']}) | "
            f"`{b['transition_in']['xfade']}` | `{b['animation']['preset']}` |"
        )

    ec = plan.get("editorial_cuts") or {}
    ret = plan.get("retention") or {}
    snd = plan.get("sound_design") or {}
    bi = plan.get("bilingual") or {}
    trk = plan.get("tracking_and_reframe") or {}
    fqc = plan.get("finishing_qc") or {}
    hr = plan.get("human_realism") or {}
    taste_applied = plan.get("applied_from_taste_memory") or []
    plan_json_p = plan["artifacts"].get("plan_json") or "pre_edit_plan.json"
    src_p = und["source_path"]
    lines += [
        "",
        "## 4. Expert Editor Diagnostics",
        f"- **Human-Realism / AI-Tell Score:** `{hr.get('human_realism_score', '-')}/100` (`{str(hr.get('verdict', '-')).upper()}`, `{hr.get('ai_tell_count', 0)}` tell(s) flagged)",
        f"- **Taste Memory Applied:** {', '.join(f'`{k}`' for k in taste_applied) or '(none yet — tweaks you approve are remembered automatically!)'}",
        f"- **Editorial Cuts:** retake drops=`{len(ec.get('retake_drops') or [])}` · filler cuts=`{ec.get('exact_filler_cut_count', 0)}` exact / `{ec.get('flagged_filler_count', 0)}` flagged · J/L seams=`{sum(1 for j in (ec.get('jl_cuts') or []) if j.get('type') != 'straight_cut')}` · est. saved=`{ec.get('estimated_time_saved_sec', 0)}s`",
        f"- **Retention & Hook:** score=`{ret.get('hook_score', '-')}/100` (`{ret.get('hook_grade', '-')}`) · dead stretches=`{ret.get('dead_stretch_count', 0)}` · A/B hook variants=`{len(ret.get('ab_hook_variants') or [])}`",
        f"- **Sound Design:** room-tone=`-42 dBFS` · SFX cues=`{snd.get('sfx_cue_count', 0)}` · music bar-sync=`{(snd.get('music_bar_sync') or {}).get('snapped_end_sec', '-')}s` (`{(snd.get('music_bar_sync') or {}).get('bars', '-')} bars`)",
        f"- **Tracking & Multi-Aspect Reframe:** aspects=`{', '.join((trk.get('reframe_plan') or {}).keys())}` · stillness beats=`{', '.join(trk.get('stillness_beats') or []) or '-'}` · tracked=`{((trk.get('tracking') or {}).get('cv2_tracked', False))}`",
        f"- **Bilingual / Script:** `{(bi.get('script_profile') or {}).get('script', 'latin')}` · mode=`{bi.get('mode', 'single_roman')}`",
        f"- **Pre-Render Finishing QC:** `{(fqc.get('overall') or 'pass').upper()}` (pass=`{fqc.get('pass_count', 0)}`, warn=`{fqc.get('warn_count', 0)}`, fail=`{fqc.get('fail_count', 0)}`)",
        "",
        "## 5. Next Steps (Review -> Approve -> Render)",
        "```bash",
        "# 1. Tweak any setting before rendering:",
        f'python ovs.py plan --plan "{plan_json_p}" --caption glass_pill --caption-type phrase_block --placement chin_track --camera ken_burns_push --focus face_eyes --tx dissolve --animation smooth_editorial',
        "",
        "# 2. Approve the plan (auto-learns your edits into Taste Memory!):",
        f'python ovs.py plan --approve "{plan_json_p}"',
        "",
        "# 3A. Render in Expert Bespoke Mode (HyperFrames + GSAP — unlimited craft):",
        f'python ovs.py blueprint --video "{src_p}" --plan "{plan_json_p}"',
        "",
        "# 3B. Or fast rough-cut preview (FFmpeg + ASS):",
        f'python ovs.py produce --video "{src_p}" --plan "{plan_json_p}" --mode preview',
        "```",
    ]
    return "\n".join(lines) + "\n"


def _render_storyboard_markdown(plan: dict[str, Any]) -> str:
    und = plan["understanding"]
    sheet = plan["artifacts"].get("storyboard_sheet")
    lines = [
        f"# Visual Storyboard — {plan['title']} (`{plan['status'].upper()}`)",
        "",
        f"- **Source:** `{und['filename']}` (`{und['aspect']}` · `{und['resolution_label']}` @ `{und['fps']} fps` · `{und['duration_sec']}s`)",
        f"- **Video Type:** `{und['video_type']}` · **Content Type:** `{und['content_type']}` · **Mood:** `{und['lighting_mood']}`",
        f"- **Engine Target:** `{plan['settings']['engine']}` · **Focus Anchor:** `{plan['settings']['camera_and_focus']['focus_mode']}`",
    ]
    if sheet:
        lines.append(f"- **Contact Sheet:** `{Path(sheet).name}` *(inspect directly with `read_file`!)*")
    lines += [
        "",
        "## Shot-by-Shot Storyboard",
    ]
    for b in plan["storyboard"]:
        sf = b["storyboard_frame"]
        frame_rel = f"storyboard_frames/{b['id']}.jpg" if sf.get("frame_image") else "(no preview frame)"
        broll_line = (
            f"`{b['broll']['asset_name']}` (`{b['broll']['layout']}` — {b['broll']['match_reason']})"
            if b["broll"]["asset_name"]
            else (
                f"None matched locally *(suggested search: `{b['broll']['search_query_suggestion']}`)*"
                if b["broll"]["search_query_suggestion"]
                else "A-roll speaker only"
            )
        )
        lines += [
            "",
            f"### {b['id']} · {_ROLE_LABELS.get(b['role'], b['role'].title())} (`{b['start']:.2f}s – {b['end']:.2f}s`, `{b['duration']:.2f}s`)",
            f"- **Frame:** `{frame_rel}` · **Shot Size:** {sf['shot_size']} · **Sample @** `{sf['timestamp_sec']:.2f}s`",
            f"- **Spoken:** {b['spoken_text'] or '*(visual / non-speech beat)*'}",
            f"- **On-Screen Title / Callout:** `{b['title']}`" + (f" · **Real Stat:** `{', '.join(b['real_numbers'])}`" if b["real_numbers"] else ""),
            f"- **Captions:** Style `{b['captions']['style']}` · Type `{b['captions']['type']}` · Placement `{b['captions']['placement']}` · Max `{b['captions']['max_words']}` words",
            f"- **B-Roll:** {broll_line}",
            f"- **Camera & Focus:** `{b['camera']['style']}` — {b['camera']['move_desc']} · Focus `{b['camera']['focus_mode']}` @ `({b['camera']['focus_anchor']['x']}, {b['camera']['focus_anchor']['y']})` ({b['camera']['focus_note']})",
            f"- **Transition In:** FFmpeg `{b['transition_in']['xfade']}` · HyperFrames `{b['transition_in']['optical_kind']}` (`{b['transition_in']['duration_sec']}s`) · SFX `{b['transition_in']['sfx_cue']}`",
            f"- **Animation & Elements:** `{b['animation']['preset']}` (`{b['animation']['ease']}`) · Elements: {', '.join(f'`{e}`' for e in b['animation']['elements'])}",
            f"- **Composition Note:** {sf['composition_note']}",
        ]
    return "\n".join(lines) + "\n"


def _build_edl_preview(plan: dict[str, Any]) -> dict[str, Any]:
    """Produce a `custom_edl` payload directly consumable by `scene_builder.build_multi_scene_edit`."""
    scenes = []
    for b in plan["storyboard"]:
        scenes.append({
            "start": b["start"],
            "end": b["end"],
            "role": b["role"],
            "headline": b["title"],
            "script_text": b["spoken_text"],
            "broll": b["broll"]["asset_name"] or "",
            "broll_layout": b["broll"]["layout"],
            "caption_style": b["captions"]["style"],
            "caption_type": b["captions"]["type"],
            "caption_placement": b["captions"]["placement"],
            "camera_style": b["camera"]["style"],
            "focus_mode": b["camera"]["focus_mode"],
            "transition_in": b["transition_in"]["xfade"],
            "animation_preset": b["animation"]["preset"],
        })
    return {
        "_provider": "ovs_pre_edit_plan",
        "_model": f"v{plan['plan_version']}",
        "hook_title": plan["title"],
        "music_mood": plan["settings"]["audio"]["music_mode"],
        "scenes": scenes,
    }


# ---------------------------------------------------------------------------
# Core Builder & Updater
# ---------------------------------------------------------------------------
def _apply_overrides_to_plan(plan: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    """Apply explicit user/agent overrides consistently across global settings & storyboard."""
    st = plan["settings"]
    caps = st["captions"]
    cam = st["camera_and_focus"]
    broll = st["broll"]
    tx = st["transitions"]
    anim = st["animations"]
    col = st["color_and_clarity"]
    aud = st["audio"]
    exp = st["pacing_and_export"]

    if overrides.get("title"):
        plan["title"] = str(overrides["title"]).strip()
    if overrides.get("engine"):
        st["engine"] = str(overrides["engine"])
    if overrides.get("caption_style") and overrides["caption_style"] != "auto":
        caps["style"] = str(overrides["caption_style"])
        caps["cohesive_family"] = caps["style"] != "multi_mix"
    if overrides.get("caption_type") and overrides["caption_type"] != "auto":
        caps["type"] = str(overrides["caption_type"])
        caps["max_words"] = _CAPTION_TYPE_MAX_WORDS.get(caps["type"], 3)
    if overrides.get("caption_placement") and overrides["caption_placement"] != "auto":
        caps["placement"] = str(overrides["caption_placement"])
    if overrides.get("camera_style") and overrides["camera_style"] != "auto":
        cam["default_style"] = str(overrides["camera_style"])
    if overrides.get("focus_mode") and overrides["focus_mode"] != "auto":
        mode, anc, note = _resolve_focus(plan["understanding"], str(overrides["focus_mode"]))
        cam["focus_mode"] = mode
        cam["focus_anchor"] = anc
        cam["focus_note"] = note
        cam["protect_top_badge"] = mode == "top_badge_locked" or bool(plan["understanding"].get("protect_top_badge"))
    if overrides.get("transition_style") and overrides["transition_style"] != "auto":
        tx["default_style"] = str(overrides["transition_style"])
    if overrides.get("animation_preset") and overrides["animation_preset"] != "auto":
        ap = str(overrides["animation_preset"])
        anim["default_preset"] = ap
        anim["ease"] = _ANIMATION_EASES.get(ap, "power2.out")
    if overrides.get("broll_layout") and overrides["broll_layout"] != "auto":
        bl = str(overrides["broll_layout"])
        broll["default_layout"] = bl
        broll["enabled"] = bl != "none"
    if overrides.get("lut"):
        col["lut"] = str(overrides["lut"])
    if overrides.get("clarity") is not None:
        col["clarity"] = round(max(0.0, min(0.35, float(overrides["clarity"]))), 2)
    if overrides.get("lufs") is not None:
        aud["target_lufs"] = round(float(overrides["lufs"]), 1)
    if overrides.get("music_mode"):
        aud["music_mode"] = str(overrides["music_mode"])
    if overrides.get("pacing"):
        exp["pacing"] = str(overrides["pacing"])
    if overrides.get("resolution"):
        exp["resolution"] = str(overrides["resolution"])
    if overrides.get("no_endcard"):
        exp["endcard_sec"] = 0.0
        anim["endcard"] = False
    elif overrides.get("endcard_sec") is not None:
        es = max(0.0, float(overrides["endcard_sec"]))
        exp["endcard_sec"] = round(es, 2)
        anim["endcard"] = es >= 1.0
    if overrides.get("cta"):
        exp["endcard_cta"] = str(overrides["cta"]).strip()

    # Propagate global overrides down to each storyboard beat
    for i, b in enumerate(plan["storyboard"]):
        if overrides.get("caption_style") and overrides["caption_style"] != "auto":
            if caps["style"] == "multi_mix":
                mix_pool = ["hormozi_pop", "glass_pill", "two_tone_editorial", "karaoke_highlight", "stacked_punch", "reel_bounce"]
                b["captions"]["style"] = mix_pool[i % len(mix_pool)]
            else:
                b["captions"]["style"] = caps["style"]
        if overrides.get("caption_type") and overrides["caption_type"] != "auto":
            b["captions"]["type"] = caps["type"]
            b["captions"]["max_words"] = caps["max_words"]
        if overrides.get("caption_placement") and overrides["caption_placement"] != "auto":
            b["captions"]["placement"] = caps["placement"]
        if overrides.get("camera_style") and overrides["camera_style"] != "auto":
            cs = cam["default_style"]
            b["camera"]["style"] = cs
            b["camera"]["move_desc"] = _ROLE_CAMERA_DESC.get(cs, "Eased motion move")
        if overrides.get("focus_mode") and overrides["focus_mode"] != "auto":
            b["camera"]["focus_mode"] = cam["focus_mode"]
            b["camera"]["focus_anchor"] = dict(cam["focus_anchor"])
            b["camera"]["focus_note"] = cam.get("focus_note", "")
        if overrides.get("transition_style") and overrides["transition_style"] != "auto" and i > 0:
            txs = tx["default_style"]
            b["transition_in"]["xfade"] = txs
            b["transition_in"]["optical_kind"] = _XFADE_TO_OPTICAL.get(txs, "sweep")
        if overrides.get("animation_preset") and overrides["animation_preset"] != "auto":
            b["animation"]["preset"] = anim["default_preset"]
            b["animation"]["ease"] = anim["ease"]
        if overrides.get("broll_layout") and overrides["broll_layout"] != "auto":
            bl = broll["default_layout"]
            if bl == "none":
                b["broll"]["enabled"] = False
                b["broll"]["layout"] = "none"
            elif b["broll"]["asset_name"]:
                b["broll"]["enabled"] = True
                b["broll"]["layout"] = bl

    if overrides.get("approve"):
        plan["status"] = "approved"
        plan["approved_at"] = time.strftime("%Y-%m-%d %H:%M")

    plan["updated_at"] = time.strftime("%Y-%m-%d %H:%M")
    plan["edl_preview"] = _build_edl_preview(plan)
    return plan


def write_plan_artifacts(
    plan: dict[str, Any],
    out_dir: Path,
    *,
    video_path: Path | None = None,
    render_frames: bool = True,
) -> dict[str, str]:
    """Persist `pre_edit_plan.json`, `PRE_EDIT_PLAN.md`, `STORYBOARD.md`, and optional storyboard frames."""
    out_dir.mkdir(parents=True, exist_ok=True)
    plan_json = out_dir / "pre_edit_plan.json"
    plan_md = out_dir / "PRE_EDIT_PLAN.md"
    sb_md = out_dir / "STORYBOARD.md"

    # Snapshot previous revision safely inside plan_history/ if present
    if plan_json.exists():
        hist_dir = out_dir / "plan_history"
        hist_dir.mkdir(parents=True, exist_ok=True)
        prev = _safe_load_json(plan_json)
        pv = prev.get("plan_version") or 1
        snap = hist_dir / f"pre_edit_plan_v{pv}_{int(time.time())}.json"
        shutil.copy2(str(plan_json), str(snap))

    sheet_path: Path | None = None
    if render_frames:
        vp = video_path or Path(str(plan["understanding"].get("source_path") or ""))
        sheet_path = build_storyboard_sheet(
            vp,
            plan["storyboard"],
            out_dir,
            plan["understanding"].get("aspect", "9:16"),
            bool(plan["understanding"].get("protect_top_badge")),
        )

    plan["artifacts"] = {
        "plan_json": str(plan_json.resolve()),
        "plan_md": str(plan_md.resolve()),
        "storyboard_md": str(sb_md.resolve()),
        "storyboard_review_html": str((out_dir / "STORYBOARD_REVIEW.html").resolve()),
        "storyboard_sheet": str(sheet_path.resolve()) if sheet_path else plan.get("artifacts", {}).get("storyboard_sheet", ""),
        "storyboard_frames_dir": str((out_dir / "storyboard_frames").resolve()),
    }
    plan_json.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    plan_md.write_text(_render_plan_markdown(plan), encoding="utf-8")
    sb_md.write_text(_render_storyboard_markdown(plan), encoding="utf-8")
    try:
        import review_html
        review_html.build_review_html(plan, out_dir / "STORYBOARD_REVIEW.html")
    except Exception:
        pass
    return plan["artifacts"]


def _attach_expert_diagnostics(
    plan: dict[str, Any],
    segs: list[dict[str, Any]],
    *,
    video_path: Path | None = None,
    aspects: list[str] | None = None,
    bilingual_mode: str = "auto",
    bpm: float = 110.0,
    humanize: bool = True,
) -> dict[str, Any]:
    """Attach v8.4 human-editor diagnostics (cuts, tracking/reframe, retention, sound, bilingual, realism, QC)."""
    und = plan.get("understanding") or {}
    st = plan.get("settings") or {}
    sb = plan.get("storyboard") or []
    dur = float(und.get("duration_sec") or 0.0)
    vp = video_path if (video_path and video_path.exists()) else Path(str(und.get("source_path") or ""))

    ec = (
        editorial_cuts.build_editorial_cut_plan(segs, dur, storyboard=sb)
        if (segs or not plan.get("editorial_cuts"))
        else {**plan["editorial_cuts"], "jl_cuts": editorial_cuts.plan_jl_cuts(sb)}
    )
    trk = smart_tracker.track_subject_video(vp) if vp.exists() else {"cv2_tracked": False, "anchor": (st.get("camera_and_focus") or {}).get("focus_anchor") or {"x": 0.5, "y": 0.36}, "keyframes": []}
    eff_anchor = trk["anchor"] if trk.get("cv2_tracked") else ((st.get("camera_and_focus") or {}).get("focus_anchor") or {"x": 0.5, "y": 0.36})
    reframe = smart_tracker.build_reframe_plan(
        int(und.get("width") or 1080),
        int(und.get("height") or 1920),
        eff_anchor,
        aspects or ["9:16", "1:1", "16:9"],
        face_box=und.get("face_box"),
        protect_top_badge=bool((st.get("camera_and_focus") or {}).get("protect_top_badge")),
        caption_placement=str((st.get("captions") or {}).get("placement") or "safe_bottom"),
    )
    stillness = smart_tracker.suggest_stillness_beats(sb)
    ret = retention_editor.analyze_retention(plan)
    snd = sound_designer.build_sound_design_plan(plan, bpm=bpm)
    bi_segs = segs or [{"start": b["start"], "end": b["end"], "text": b.get("spoken_text") or ""} for b in sb]
    bi = bilingual_captions.format_bilingual_segments(bi_segs, mode=bilingual_mode or "auto")
    if "captions" in st:
        st["captions"]["bilingual_mode"] = bi["mode"]
        st["captions"]["script_detected"] = (bi.get("script_profile") or {}).get("script", "latin")

    plan["editorial_cuts"] = ec
    plan["tracking_and_reframe"] = {"tracking": trk, "stillness_beats": stillness, "reframe_plan": reframe}
    plan["retention"] = ret
    plan["sound_design"] = snd
    plan["bilingual"] = bi
    if humanize:
        human_realism.apply_human_realism_pass(plan, sample_palette=vp.exists())
    else:
        plan["human_realism"] = human_realism.audit_human_realism(plan)
    plan["finishing_qc"] = finishing_qc.run_finishing_qc(plan, video_path=None)
    return plan


def create_plan(
    target: Path | str,
    *,
    prompt: str = "",
    client: str = "",
    episode: str = "",
    title: str = "",
    cta: str = "",
    engine: str = "blueprint",
    caption_style: str = "auto",
    caption_type: str = "auto",
    caption_placement: str = "auto",
    camera_style: str = "auto",
    focus_mode: str = "auto",
    transition_style: str = "auto",
    animation_preset: str = "auto",
    broll_layout: str = "auto",
    lut: str = "",
    clarity: float | None = None,
    lufs: float | None = None,
    music_mode: str = "",
    pacing: str = "auto",
    resolution: str = "auto",
    endcard_sec: float = 3.2,
    no_endcard: bool = False,
    allow_transcribe: bool = True,
    render_frames: bool = True,
    approve: bool = False,
    out_dir: Path | None = None,
    aspects: list[str] | None = None,
    use_taste: bool = True,
    bilingual_mode: str = "auto",
    bpm: float = 110.0,
    humanize: bool = True,
    goal: str = "auto",
) -> dict[str, Any]:
    """Analyze a raw video (or project folder) and generate the Pre-Edit Plan + Visual Storyboard."""
    tp = Path(target)
    if tp.exists() and tp.is_file():
        video_path = tp.resolve()
        if client or episode:
            inf_client, inf_ep = _infer_client_episode(video_path)
            proj = resolve_project(episode or inf_ep, client=client or inf_client, must_exist=False)
        else:
            proj = resolve_project(str(video_path), must_exist=False)
    else:
        proj = resolve_project(str(target), client=client or None, must_exist=False)
        videos = sorted(f for f in proj.raw_dir.iterdir() if f.is_file() and f.suffix.lower() in VIDEO_EXTS) if proj.raw_dir.exists() else []
        if not videos:
            raise FileNotFoundError(f"No raw video found in {target}")
        video_path = videos[0].resolve()

    dest_dir = out_dir.resolve() if out_dir else proj.analysis_dir
    dest_dir.mkdir(parents=True, exist_ok=True)

    # Brand & learned style context
    brand_data = _safe_load_json(proj.client_dir / "brand.json")
    brand_name = str(brand_data.get("business_name") or proj.client.replace("_", " ").title())
    accent_hex = str(brand_data.get("brand_color") or brand_data.get("accent_color") or "#f5c96a")
    accent_soft = _readable_hex(accent_hex)
    cta_text = cta or str(brand_data.get("default_cta") or f"Follow {brand_name}").split("/")[0].strip()
    glossary = dict(brand_data.get("spelling_fixes") or brand_data.get("glossary") or {})
    biz_summary = ""
    if brand_data:
        try:
            import brand_kit
            biz_summary = brand_kit.format_business_summary(brand_data)
        except Exception:
            biz_summary = str(brand_data.get("summary") or "")

    learned = _safe_load_json(proj.client_dir / "learned_style.json")
    l_prefs = learned.get("preferences") or {}

    brief: dict[str, Any] = {}
    for bf in ("brief.json", "ad_brief.json"):
        brief.update(_safe_load_json(proj.raw_dir / bf))

    # 1. Understand raw video
    intel = _understand_video(video_path, brief)

    # 2. Load/transcribe speech & segment narrative beats
    segs, tr_src, tr_path = _load_segments_and_words(
        video_path, dest_dir, proj.raw_dir,
        brand_name=brand_name, biz_summary=biz_summary, glossary=glossary,
        allow_transcribe=allow_transcribe,
    )
    total_dur = intel["duration_sec"] or (segs[-1]["end"] if segs else 15.0)
    intel["duration_sec"] = round(float(total_dur), 2)

    # Run script analysis safely
    if segs:
        sa = script_intel.analyze_script(segs, content_intel={"video_type": intel["video_type"], "content_type": intel["content_type"], "recommended_plan": intel["style_recommendation"]}, assets_dir=proj.assets_dir, out_dir=None)
    else:
        sa = {
            "total_words": 0,
            "speaking_wpm": 0.0,
            "keywords": [],
            "extracted_real_numbers": [],
            "alerts": ["NO_TRANSCRIPT: No transcript.json or script.txt found yet — run transcription (Whisper) or add script.txt to unlock spoken beat analysis."],
            "filler_hits": [],
        }

    raw_beats = _build_beats_from_segments(segs, total_dur)

    # 3. Synthesize creative choices from prompt + goal_intel + content_intel + director + brand
    dir_plan = director.direct_prompt(prompt or f"{intel['content_type'].replace('_', ' ')} video")
    rec_style = intel.get("style_recommendation") or {}
    transcript_str = " ".join(str(s.get("text") or "") for s in segs)
    conv_strategy = goal_intel.classify_goal_and_funnel(
        prompt=prompt,
        transcript_text=transcript_str,
        brief=brand_data,
        video_type=str(intel.get("video_type") or "presenter_product_demo"),
        total_dur=total_dur,
        is_vertical=(intel.get("aspect") == "9:16"),
        requested_goal=goal,
    )
    goal_style = conv_strategy.get("recommended_style") or {}
    if goal != "auto" or conv_strategy.get("goal_confidence", 0) >= 75:
        intel["content_type"] = conv_strategy["content_type"]
    combined_prompt = " ".join(x for x in [prompt, biz_summary[:120], intel["content_type"].replace("_", " ")] if x)

    want_multi_mix = (caption_style == "multi_mix") or any(
        k in (prompt or "").lower() for k in ("multi caption", "multiple caption", "different caption", "mix caption", "varied caption")
    )
    if caption_style not in ("", "auto", "multi_mix"):
        eff_cap_style = caption_style
    elif want_multi_mix:
        eff_cap_style = "multi_mix"
    else:
        eff_cap_style = creative_presets.detect_caption_style_from_prompt(combined_prompt, requested="auto")
        if eff_cap_style == "editorial_frameless":
            eff_cap_style = str(l_prefs.get("caption_style") or goal_style.get("caption_style") or rec_style.get("caption_style") or eff_cap_style)

    eff_cap_type = _pick_caption_type(intel["content_type"], float(sa.get("speaking_wpm") or 0.0), prompt, caption_type)
    eff_cap_place = creative_presets.detect_placement_from_prompt(prompt, requested=caption_placement)
    if eff_cap_place == "safe_bottom" and caption_placement == "auto" and intel["video_type"] == "talking_head" and intel.get("face_box"):
        eff_cap_place = "chin_track"

    eff_cam_default = creative_presets.detect_camera_style_from_prompt(combined_prompt, requested=camera_style)
    if camera_style == "auto" and not prompt:
        eff_cam_default = str(l_prefs.get("camera_style") or goal_style.get("camera_style") or eff_cam_default)
    eff_focus_mode, eff_focus_anchor, eff_focus_note = _resolve_focus(intel, creative_presets.detect_focus_mode_from_prompt(combined_prompt, focus_mode))
    eff_tx_default = transition_style if transition_style not in ("", "auto") else str(l_prefs.get("transition_style") or goal_style.get("transition") or rec_style.get("transition") or dir_plan["pacing"]["transition"] or "dissolve")
    eff_anim_preset = _pick_animation_preset(intel["content_type"], prompt, animation_preset)
    eff_ease = _ANIMATION_EASES.get(eff_anim_preset, "power2.out")

    eff_lut = lut or str(brand_data.get("default_lut") or l_prefs.get("lut") or goal_style.get("lut") or rec_style.get("lut") or dir_plan["color_grading"]["lut"] or "neutral_film_balance.cube")
    eff_lighting_preset = creative_presets.detect_lighting_preset_from_prompt(combined_prompt, requested="auto", mood=str(intel.get("lighting_mood") or ""))
    if not prompt and goal_style.get("lighting_preset") and "backlit" not in str(intel.get("lighting_mood") or ""):
        eff_lighting_preset = str(goal_style["lighting_preset"])
    eff_clarity = round(max(0.0, min(0.35, float(clarity if clarity is not None else (l_prefs.get("clarity") or dir_plan["color_grading"].get("clarity") or 0.14)))), 2)
    eff_lufs = round(float(lufs if lufs is not None else (l_prefs.get("target_lufs") or rec_style.get("target_lufs") or dir_plan["music"].get("target_lufs") or -14.0)), 1)
    eff_music_mode = music_mode or str(dir_plan["music"].get("mood") or "auto")
    eff_endcard = 0.0 if no_endcard else max(0.0, round(float(endcard_sec), 2))
    eff_res = resolution if resolution != "auto" else ("4k" if intel["is_4k"] else "1080p")

    # Dynamic per-beat mix (still keeps ONE cohesive caption style unless multi_mix!)
    auto_mix = creative_presets.build_dynamic_auto_mix(
        [{"script_text": b["text"], "has_broll": False} for b in raw_beats],
        prompt=combined_prompt,
        requested_cap="multi_mix" if want_multi_mix else eff_cap_style,
        requested_place=eff_cap_place,
        requested_cam=camera_style,
        requested_tx=transition_style,
    )

    # 4. Match local B-roll & build shot-by-shot Storyboard
    broll_candidates = _scan_local_broll(proj.assets_dir, proj.raw_dir, video_path)
    used_broll: set[Path] = set()
    storyboard: list[dict[str, Any]] = []
    matched_broll_count = 0
    missing_broll_beats: list[str] = []

    for i, b in enumerate(raw_beats):
        bid = f"B{i + 1:02d}"
        dur = max(0.5, round(b["end"] - b["start"], 2))
        b_title, callout = _extract_headline(b["text"], _ROLE_LABELS.get(b["role"], f"Beat {i + 1}"))
        real_nums = [m.group(0).strip() for m in script_intel.NUMBER_RE.finditer(b["text"]) if any(c.isdigit() for c in m.group(0))]
        if callout and callout not in real_nums:
            real_nums.insert(0, callout)

        b_asset, b_reason = (None, "") if broll_layout == "none" else _match_broll_asset(b["text"], broll_candidates, used_broll)
        b_layout = _pick_broll_layout(b["role"], b_asset, bool(intel.get("face_box")), broll_layout)
        suggestion = "" if b_asset else _suggest_broll_query(b["text"], b["role"])
        if b_asset:
            matched_broll_count += 1
        elif suggestion and b["role"] not in ("cta",):
            missing_broll_beats.append(f"{bid}: {suggestion}")

        mix_i = auto_mix[i] if i < len(auto_mix) else {}
        cap_s = mix_i.get("caption_style") or eff_cap_style
        cap_p = mix_i.get("caption_placement") or eff_cap_place
        cam_s = mix_i.get("camera_style") or eff_cam_default
        tx_s = "none" if i == 0 else (mix_i.get("transition_in") or eff_tx_default)
        opt_kind = _XFADE_TO_OPTICAL.get(tx_s, "sweep")
        tx_dur = 0.0 if tx_s in ("none", "hard_cut") else float(dir_plan["pacing"].get("transition_dur") or 0.36)
        sfx_cue = "hook_hit" if i == 0 else ("none" if tx_s in ("none", "hard_cut") else f"whoosh_{opt_kind}")

        # Pick keyword highlights strictly from actual spoken words
        kw_hits = [
            w for w in re.findall(r"[a-zA-Z0-9%$₹]+", b["text"])
            if w.lower() not in script_intel.STOP_WORDS and (len(w) >= 5 or any(c.isdigit() for c in w))
        ][:2]

        # Subtle parallax drift direction alternates per beat
        drift_x = 0 if cam_s == "calm_tripod" else (-8 if i % 2 == 1 else (8 if i > 0 else 0))
        zoom_to = 1.00 if cam_s == "calm_tripod" else (1.09 if cam_s in ("snap_hook_zoom", "punch_zoom") else 1.055)
        elements = _compute_elements_for_beat(b, len(raw_beats), bool(b_asset), real_nums)

        ts_sample = round(b["start"] + dur * 0.42, 2)
        comp_note = (
            "Anchor zoom at top edge (y=0%) to protect burned-in badge; keep title below top 14%."
            if intel.get("protect_top_badge")
            else (
                "Keep overlays & captions outside speaker face box; use clear lower/upper safe zone."
                if intel.get("face_box")
                else "Keep product/subject centered with generous margin around caption safe area."
            )
        )

        storyboard.append({
            "id": bid,
            "index": i + 1,
            "start": b["start"],
            "end": b["end"],
            "duration": dur,
            "role": b["role"],
            "title": b_title,
            "callout": callout,
            "spoken_text": b["text"],
            "real_numbers": real_nums[:4],
            "captions": {
                "style": cap_s,
                "bespoke_mode": _CAPTION_STYLE_TO_BESPOKE_MODE.get(cap_s, "mode-glass"),
                "type": eff_cap_type,
                "placement": cap_p,
                "max_words": _CAPTION_TYPE_MAX_WORDS.get(eff_cap_type, 3),
                "highlight_words": kw_hits,
            },
            "broll": {
                "enabled": bool(b_asset) and b_layout != "none",
                "layout": b_layout,
                "asset_path": str(b_asset.resolve()) if b_asset else "",
                "asset_name": b_asset.name if b_asset else "",
                "match_reason": b_reason,
                "search_query_suggestion": suggestion,
                "duration_sec": min(dur, 3.2) if b_asset else 0.0,
            },
            "camera": {
                "style": cam_s,
                "move_desc": _ROLE_CAMERA_DESC.get(cam_s, "Eased motion move"),
                "zoom_from": 1.00,
                "zoom_to": zoom_to,
                "drift_x": drift_x,
                "focus_mode": eff_focus_mode,
                "focus_anchor": dict(eff_focus_anchor),
                "focus_note": eff_focus_note,
            },
            "transition_in": {
                "xfade": tx_s,
                "optical_kind": opt_kind,
                "duration_sec": round(tx_dur, 2),
                "sfx_cue": sfx_cue,
            },
            "animation": {
                "preset": eff_anim_preset,
                "ease": eff_ease,
                "elements": elements,
            },
            "storyboard_frame": {
                "timestamp_sec": ts_sample,
                "frame_image": "",
                "shot_size": _SHOT_SIZES.get(b["role"], "MS"),
                "composition_note": comp_note,
            },
        })

    # Determine next plan version without clobbering history
    existing_plan = _safe_load_json(dest_dir / "pre_edit_plan.json")
    plan_version = int(existing_plan.get("plan_version") or 0) + 1
    video_title = title or (storyboard[0]["title"] if storyboard else f"{brand_name} — {proj.project}")

    plan: dict[str, Any] = {
        "schema_version": "1.0",
        "plan_version": plan_version,
        "status": "approved" if approve else "draft",
        "created_at": time.strftime("%Y-%m-%d %H:%M"),
        "updated_at": time.strftime("%Y-%m-%d %H:%M"),
        "approved_at": time.strftime("%Y-%m-%d %H:%M") if approve else "",
        "client": proj.client,
        "episode": proj.project,
        "brand": {
            "name": brand_name,
            "accent_hex": accent_hex,
            "accent_soft_hex": accent_soft,
            "summary": biz_summary,
        },
        "title": video_title,
        "prompt": prompt,
        "director_look": dir_plan.get("label", ""),
        "understanding": intel,
        "script_analysis": {
            "source": tr_src,
            "transcript_path": tr_path,
            "total_words": int(sa.get("total_words") or 0),
            "speaking_wpm": float(sa.get("speaking_wpm") or 0.0),
            "keywords": list(sa.get("keywords") or []),
            "extracted_real_numbers": list(sa.get("extracted_real_numbers") or []),
            "alerts": list(sa.get("alerts") or []),
            "filler_count": len(sa.get("filler_hits") or []),
        },
        "settings": {
            "engine": engine,
            "captions": {
                "enabled": True,
                "style": eff_cap_style,
                "bespoke_mode": _CAPTION_STYLE_TO_BESPOKE_MODE.get(eff_cap_style, "mode-glass"),
                "type": eff_cap_type,
                "placement": eff_cap_place,
                "max_words": _CAPTION_TYPE_MAX_WORDS.get(eff_cap_type, 3),
                "cohesive_family": not want_multi_mix,
                "accent_hex": accent_soft,
                "safe_margin_bottom_pct": 27 if intel["aspect"] == "9:16" else 11,
            },
            "broll": {
                "enabled": broll_layout != "none",
                "default_layout": broll_layout,
                "auto_fetch_stock": False,
                "matched_count": matched_broll_count,
                "local_pool_count": len(broll_candidates),
                "missing_beats": missing_broll_beats,
            },
            "camera_and_focus": {
                "default_style": eff_cam_default,
                "focus_mode": eff_focus_mode,
                "focus_anchor": eff_focus_anchor,
                "focus_note": eff_focus_note,
                "protect_top_badge": bool(intel.get("protect_top_badge")),
                "max_zoom": 1.09 if intel["is_4k"] else 1.07,
                "parallax_drift": eff_cam_default != "calm_tripod",
            },
            "transitions": {
                "default_style": eff_tx_default,
                "duration_sec": float(dir_plan["pacing"].get("transition_dur") or 0.36),
                "optical_overlay_enabled": True,
            },
            "animations": {
                "default_preset": eff_anim_preset,
                "ease": eff_ease,
                "progress_bar": False,
                "hero_title_card": True,
                "chapter_pills": True,
                "logo_bug": not bool(intel.get("protect_top_badge")),
                "endcard": eff_endcard >= 1.0,
            },
            "color_and_clarity": {
                "lut": eff_lut,
                "lighting_preset": eff_lighting_preset,
                "auto_exposure": bool(l_prefs.get("fix_exposure", True)),
                "clarity": eff_clarity,
                "grain": 0,
                "vignette": True,
                "letterbox_matte": bool(dir_plan["color_grading"].get("letterbox", False)),
                "preserve_native_res": True,
                "preserve_source_fps": True,
            },
            "audio": {
                "voice_repair_rnnoise": True,
                "voice_preset": str(rec_style.get("voice_preset") or "broadcast_warm"),
                "music_mode": eff_music_mode,
                "music_track": "",
                "duck_preset": str(rec_style.get("duck_preset") or dir_plan["music"].get("duck_preset") or "balanced"),
                "music_gap_db": int(rec_style.get("music_gap_db") or dir_plan["music"].get("music_gap_db") or 18),
                "target_lufs": eff_lufs,
                "sfx_enabled": True,
                "sfx_density": str(dir_plan["sound_effects"].get("density") or "crisp_minimal"),
            },
            "pacing_and_export": {
                "pacing": pacing,
                "trim_silence": False,
                "resolution": eff_res,
                "fps": intel["fps"],
                "aspect": intel["aspect"],
                "endcard_sec": eff_endcard,
                "endcard_cta": cta_text,
                "watermark": "DRAFT - APPROVAL COPY",
            },
        },
        "storyboard": storyboard,
        "artifacts": {},
    }
    plan["conversion_strategy"] = conv_strategy
    plan["applied_from_taste_memory"] = []
    plan["edl_preview"] = _build_edl_preview(plan)
    _attach_expert_diagnostics(plan, segs, video_path=video_path, aspects=aspects, bilingual_mode=bilingual_mode, bpm=bpm, humanize=humanize)

    # Pre-apply learned client Taste Memory (explicit CLI flags always win!)
    if use_taste and proj.client != "external":
        explicit: set[str] = set()
        for fname, val in (
            ("caption_style", caption_style != "auto"),
            ("caption_type", caption_type != "auto"),
            ("caption_placement", caption_placement != "auto"),
            ("camera_style", camera_style != "auto"),
            ("focus_mode", focus_mode != "auto"),
            ("transition_style", transition_style != "auto"),
            ("animation_preset", animation_preset != "auto"),
            ("broll_layout", broll_layout != "auto"),
            ("lut", bool(lut)),
            ("clarity", clarity is not None),
            ("lufs", lufs is not None),
            ("pacing", pacing != "auto"),
            ("resolution", resolution != "auto"),
            ("endcard_sec", no_endcard or endcard_sec != 3.2),
            ("bilingual_mode", bilingual_mode != "auto"),
        ):
            if val:
                explicit.add(fname)
        t_ov = taste_memory.get_learned_overrides(proj.client, explicit_fields=explicit)
        if t_ov:
            ov_mapped = {
                "engine": t_ov.get("engine"),
                "caption_style": t_ov.get("caption_style"),
                "caption_type": t_ov.get("caption_type"),
                "caption_placement": t_ov.get("caption_placement"),
                "camera_style": t_ov.get("camera_style"),
                "focus_mode": t_ov.get("focus_mode"),
                "transition_style": t_ov.get("transition_style"),
                "animation_preset": t_ov.get("animation_preset"),
                "broll_layout": t_ov.get("broll_layout"),
                "lut": t_ov.get("lut"),
                "clarity": t_ov.get("clarity"),
                "lufs": t_ov.get("target_lufs"),
                "pacing": t_ov.get("pacing"),
                "resolution": t_ov.get("resolution"),
                "endcard_sec": t_ov.get("endcard_sec"),
            }
            _apply_overrides_to_plan(plan, ov_mapped)
            plan["applied_from_taste_memory"] = sorted(t_ov.keys())
            plan["finishing_qc"] = finishing_qc.run_finishing_qc(plan, video_path=None)

    und_r = plan["understanding"]
    st_r = plan["settings"]
    wpm_r = float((plan.get("script_analysis") or {}).get("speaking_wpm") or 0.0)
    plan["suitability_rationale"] = {
        "caption_style_and_type": (
            f"Picked `{st_r['captions']['style']}` ({st_r['captions']['type']}, max {st_r['captions']['max_words']} words, `{st_r['captions']['placement']}`) "
            f"for `{und_r['video_type']}` / `{und_r['content_type']}` at {wpm_r:.0f} WPM — "
            f"{'one cohesive style across the whole edit' if st_r['captions']['cohesive_family'] else 'multi-mix requested'}."
        ),
        "color_and_clarity": (
            f"Picked `{st_r['color_and_clarity']['lut']}` for `{und_r['lighting_mood']}` lighting "
            f"with skin-safe clarity `{st_r['color_and_clarity']['clarity']}` and `grain=0` (native {und_r['resolution_label']})."
        ),
        "transitions": (
            f"Picked `{st_r['transitions']['default_style']}` ({st_r['transitions']['duration_sec']}s) "
            f"balanced with straight hard cuts for natural human-editor rhythm."
        ),
        "broll": (
            f"Layout `{st_r['broll']['default_layout']}` — matched {st_r['broll']['matched_count']}/{st_r['broll']['local_pool_count']} "
            f"local clip(s) while protecting {'face box' if und_r.get('face_box') else 'focal subject'}."
        ),
        "animations": (
            f"Picked `{st_r['animations']['default_preset']}` (`{st_r['animations']['ease']}`) "
            f"paired with script-driven SVG/GSAP motion blocks from real spoken beats."
        ),
    }

    write_plan_artifacts(plan, dest_dir, video_path=video_path, render_frames=render_frames)
    # Save baseline draft snapshot so future `--approve` learns your exact edits!
    baseline_p = dest_dir / "draft_baseline.json"
    if not approve:
        baseline_p.write_text(json.dumps(plan, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return plan


def load_plan(plan_path: Path | str) -> dict[str, Any]:
    p = Path(plan_path)
    if not p.exists():
        raise FileNotFoundError(f"Plan file not found: {p}")
    data = _safe_load_json(p)
    if not data or "storyboard" not in data:
        raise ValueError(f"Invalid pre_edit_plan.json: {p}")
    return data


def discover_plan(analysis_dir: Path) -> Path | None:
    cand = analysis_dir / "pre_edit_plan.json"
    return cand if cand.exists() else None


def print_plan_summary(plan: dict[str, Any]) -> None:
    und = plan["understanding"]
    st = plan["settings"]
    print(f"\n=== Pre-Edit Plan v{plan['plan_version']} [{plan['status'].upper()}]: {plan['title']} ===")
    print(f"Video   : {und['filename']} ({und['resolution_label']} @ {und['fps']}fps, {und['duration_sec']}s, {und['aspect']})")
    print(f"Intel   : type={und['video_type']} ({und['video_type_confidence']}%) | content={und['content_type']} | mood={und['lighting_mood']} | top_badge={und['protect_top_badge']}")
    print(f"Captions: style={st['captions']['style']} | type={st['captions']['type']} | place={st['captions']['placement']} | max_words={st['captions']['max_words']}")
    print(f"Camera  : {st['camera_and_focus']['default_style']} | focus={st['camera_and_focus']['focus_mode']} @ ({st['camera_and_focus']['focus_anchor']['x']}, {st['camera_and_focus']['focus_anchor']['y']})")
    print(f"FX      : tx={st['transitions']['default_style']} | anim={st['animations']['default_preset']} ({st['animations']['ease']}) | broll={st['broll']['default_layout']} ({st['broll']['matched_count']} matched)")
    print(f"Grade   : lut={st['color_and_clarity']['lut']} | clarity={st['color_and_clarity']['clarity']} | grain=0 | lufs={st['audio']['target_lufs']}")
    print(f"Engine  : {st['engine']} | res={st['pacing_and_export']['resolution']} | endcard={st['pacing_and_export']['endcard_sec']}s")
    ret = plan.get("retention") or {}
    ec = plan.get("editorial_cuts") or {}
    snd = plan.get("sound_design") or {}
    fqc = plan.get("finishing_qc") or {}
    hr = plan.get("human_realism") or {}
    if ret or ec or fqc or hr:
        print(f"Expert  : hook={ret.get('hook_score', '-')}/100 | human={hr.get('human_realism_score', '-')}/100 | retakes={len(ec.get('retake_drops') or [])} | fillers={ec.get('exact_filler_cut_count', 0)}/{ec.get('flagged_filler_count', 0)} | sfx={snd.get('sfx_cue_count', 0)} | qc={(fqc.get('overall') or '-').upper()}")
    if plan.get("applied_from_taste_memory"):
        print(f"Taste   : applied {', '.join(plan['applied_from_taste_memory'])}")
    rat = plan.get("suitability_rationale") or {}
    if rat:
        print("\nWhy These Settings Suit This Video:")
        for k, v in rat.items():
            print(f"  - {k.replace('_', ' ').title()}: {v}")
    print("\nStoryboard:")
    for b in plan["storyboard"]:
        br = b["broll"]["asset_name"] or (f"[suggest: {b['broll']['search_query_suggestion']}]" if b["broll"]["search_query_suggestion"] else "-")
        print(f"  {b['id']} {b['start']:5.1f}-{b['end']:5.1f}s | {b['role']:<10} | {b['title'][:30]:<30} | cam={b['camera']['style']} | tx={b['transition_in']['xfade']} | broll={br}")
    arts = plan.get("artifacts") or {}
    if arts.get("plan_md"):
        print(f"\nPlan MD    : {arts['plan_md']}")
    if arts.get("storyboard_md"):
        print(f"Storyboard : {arts['storyboard_md']}")
    if arts.get("storyboard_sheet"):
        print(f"Sheet JPG  : {arts['storyboard_sheet']}")
    if arts.get("plan_json"):
        print(f"Plan JSON  : {arts['plan_json']}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio v8.4 — Plan-First Understanding, Storyboard & Human-Realism.")
    ap.add_argument("--video", default="", help="Path to raw video file")
    ap.add_argument("--target", default="", help="Project name or '<client>/<project>' (alternative to --video)")
    ap.add_argument("--plan", default="", help="Existing pre_edit_plan.json to update")
    ap.add_argument("--show", default="", help="Show summary & storyboard for an existing pre_edit_plan.json")
    ap.add_argument("--approve", default="", nargs="?", const="__CURRENT__", help="Approve plan (path or flag alongside --plan/--video)")
    ap.add_argument("--prompt", default="", help="Creative direction prompt")
    ap.add_argument("--client", default="")
    ap.add_argument("--episode", default="")
    ap.add_argument("--title", default="")
    ap.add_argument("--cta", default="")
    ap.add_argument("--engine", choices=["blueprint", "produce"], default="")
    ap.add_argument("--caption", default="")
    ap.add_argument("--caption-type", default="")
    ap.add_argument("--placement", default="")
    ap.add_argument("--camera", default="")
    ap.add_argument("--focus", default="")
    ap.add_argument("--tx", default="")
    ap.add_argument("--animation", default="")
    ap.add_argument("--broll-layout", default="")
    ap.add_argument("--lut", default="")
    ap.add_argument("--clarity", type=float, default=None)
    ap.add_argument("--lufs", type=float, default=None)
    ap.add_argument("--music", default="")
    ap.add_argument("--pacing", default="")
    ap.add_argument("--res", choices=["auto", "1080p", "4k"], default="")
    ap.add_argument("--aspects", default="9:16,1:1,16:9", help="Comma-separated reframe & safe-zone target aspects")
    ap.add_argument("--bilingual-mode", choices=["auto", "single_roman", "single_native", "dual_line"], default="auto")
    ap.add_argument("--goal", choices=["auto", *goal_intel.VALID_GOALS], default="auto", help="Target business outcome (sales/leads/views/education/trust/event)")
    ap.add_argument("--bpm", type=float, default=110.0)
    ap.add_argument("--no-taste", action="store_true", help="Ignore learned client Taste Memory")
    ap.add_argument("--no-humanize", action="store_true", help="Audit AI tells without auto-applying De-AI restraint pass")
    ap.add_argument("--endcard-sec", type=float, default=None)
    ap.add_argument("--no-endcard", action="store_true")
    ap.add_argument("--no-transcribe", action="store_true")
    ap.add_argument("--no-frames", action="store_true")
    ap.add_argument("--auto-render", action="store_true", help="Approve auto-picked plan and immediately launch blueprint/produce")
    ap.add_argument("--mode", choices=["preview", "final"], default="preview", help="Render mode for --auto-render")
    ap.add_argument("--plan-only", action="store_true", help="Stop after writing plan & storyboard even with --auto-render")
    ap.add_argument("--out-dir", default="")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    # Mode 1: Show existing plan
    if args.show:
        plan = load_plan(Path(args.show))
        if args.json:
            print(json.dumps(plan, indent=2, ensure_ascii=False))
        else:
            print_plan_summary(plan)
        return

    overrides: dict[str, Any] = {
        "title": args.title or None,
        "engine": args.engine or None,
        "caption_style": args.caption or None,
        "caption_type": args.caption_type or None,
        "caption_placement": args.placement or None,
        "camera_style": args.camera or None,
        "focus_mode": args.focus or None,
        "transition_style": args.tx or None,
        "animation_preset": args.animation or None,
        "broll_layout": args.broll_layout or None,
        "lut": args.lut or None,
        "clarity": args.clarity,
        "lufs": args.lufs,
        "music_mode": args.music or None,
        "pacing": args.pacing or None,
        "resolution": args.res or None,
        "endcard_sec": args.endcard_sec,
        "no_endcard": args.no_endcard,
        "cta": args.cta or None,
        "approve": args.approve is not None and args.approve != "",
    }
    asp_list = [a.strip() for a in args.aspects.split(",") if a.strip()]

    # Mode 2: Update / approve existing plan file
    existing_path = args.plan or (args.approve if args.approve and args.approve != "__CURRENT__" else "")
    if existing_path and not args.video and not args.target:
        pp = Path(existing_path).resolve()
        plan = load_plan(pp)
        plan["plan_version"] = int(plan.get("plan_version") or 1) + 1
        _apply_overrides_to_plan(plan, overrides)
        out_dir = Path(args.out_dir).resolve() if args.out_dir else pp.parent
        _attach_expert_diagnostics(plan, [], aspects=asp_list, bilingual_mode=args.bilingual_mode, bpm=args.bpm, humanize=not args.no_humanize)
        # Auto-learn user's edits into Taste Memory when approving!
        if overrides["approve"] and not args.no_taste:
            base_p = pp.parent / "draft_baseline.json"
            if base_p.exists():
                draft = _safe_load_json(base_p)
                t_client = str(plan.get("client") or "default_client")
                if t_client != "external" and draft:
                    taste_memory.record_taste_from_diff(t_client, draft, plan)
        write_plan_artifacts(plan, out_dir, render_frames=not args.no_frames)
        if args.json:
            print(json.dumps(plan, indent=2, ensure_ascii=False))
        else:
            print_plan_summary(plan)
        return

    # Mode 3: Fresh video understanding + plan + storyboard generation
    target = args.video or args.target
    if not target:
        ap.error("Provide --video <raw.mp4>, --target <client/project>, --plan <pre_edit_plan.json>, or --show <pre_edit_plan.json>.")

    plan = create_plan(
        target,
        prompt=args.prompt,
        client=args.client,
        episode=args.episode,
        title=args.title,
        cta=args.cta,
        engine=args.engine or "blueprint",
        caption_style=args.caption or "auto",
        caption_type=args.caption_type or "auto",
        caption_placement=args.placement or "auto",
        camera_style=args.camera or "auto",
        focus_mode=args.focus or "auto",
        transition_style=args.tx or "auto",
        animation_preset=args.animation or "auto",
        broll_layout=args.broll_layout or "auto",
        lut=args.lut,
        clarity=args.clarity,
        lufs=args.lufs,
        music_mode=args.music,
        pacing=args.pacing or "auto",
        resolution=args.res or "auto",
        endcard_sec=3.2 if args.endcard_sec is None else args.endcard_sec,
        no_endcard=args.no_endcard,
        allow_transcribe=not args.no_transcribe,
        render_frames=not args.no_frames,
        approve=bool(overrides["approve"] or args.auto_render),
        out_dir=Path(args.out_dir) if args.out_dir else None,
        aspects=asp_list,
        use_taste=not args.no_taste,
        bilingual_mode=args.bilingual_mode,
        bpm=args.bpm,
        humanize=not args.no_humanize,
        goal=args.goal,
    )
    if args.json:
        print(json.dumps(plan, indent=2, ensure_ascii=False))
    else:
        print_plan_summary(plan)

    if args.auto_render and not args.plan_only:
        plan_json = str(plan["artifacts"].get("plan_json") or "")
        src_video = str(plan["understanding"].get("source_path") or "")
        chosen_engine = str(plan["settings"].get("engine") or "blueprint")
        if chosen_engine == "produce":
            cmd = [sys.executable, str(SRC / "core" / "produce.py"), "--video", src_video, "--plan", plan_json, "--mode", args.mode]
        else:
            cmd = [sys.executable, str(SRC / "core" / "bespoke_director.py"), "create", "--video", src_video, "--plan", plan_json]
        print(f"\n==> [auto-edit] Launching {chosen_engine} with auto-picked settings...")
        rc = subprocess.run(cmd).returncode
        if rc != 0:
            sys.exit(rc)


if __name__ == "__main__":
    main()

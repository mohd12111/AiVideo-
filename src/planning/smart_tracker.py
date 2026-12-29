#!/usr/bin/env python3
"""
Open Video Studio v8.3 — Smooth Keyframed Tracker, Safe-Zone Collision Solver
& Multi-Aspect Reframe Planner (9:16, 1:1, 16:9).

100% local, zero AI tokens. Works at full fidelity with OpenCV YuNet ONNX and
degrades cleanly to static/default anchors when OpenCV is unavailable.
  1. Smooth Keyframed Tracking: EMA smoothing + deadzone hysteresis so digital
     framing NEVER jitters across a shot.
  2. Editorial Stillness Detector: Flags high-authority beats (`proof`, `offer`,
     `cta`) where locked confident framing beats constant motion.
  3. Safe-Zone Collision Solver: Computes non-overlapping normalized rectangles
     for `{face, top_badge, captions, broll_card, chapter_pill, platform_ui}`
     and auto-nudges colliding overlays.
  4. Multi-Aspect Reframe Plan: Generates `9:16`, `1:1`, and `16:9` crop windows
     & caption reflow specs from a single approved storyboard.

Usage:
  python ovs.py track --video raw.mp4 --aspects 9:16,1:1,16:9 --out tracking.json
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
YUNET_MODEL = ROOT / "assets" / "models" / "face_detection_yunet_2023mar.onnx"

# Normalized platform UI exclusion zones [x1, y1, x2, y2]
PLATFORM_UI_ZONES: dict[str, list[dict[str, Any]]] = {
    "9:16": [
        {"name": "top_status_bar", "box": [0.0, 0.0, 1.0, 0.08]},
        {"name": "right_action_rail", "box": [0.84, 0.42, 1.0, 0.88]},
        {"name": "bottom_caption_ui", "box": [0.0, 0.87, 1.0, 1.0]},
    ],
    "1:1": [
        {"name": "bottom_feed_bar", "box": [0.0, 0.92, 1.0, 1.0]},
    ],
    "16:9": [
        {"name": "youtube_scrubber", "box": [0.0, 0.90, 1.0, 1.0]},
    ],
}


def smooth_keyframes(
    samples: list[dict[str, float]],
    *,
    alpha: float = 0.28,
    deadzone: float = 0.025,
) -> list[dict[str, float]]:
    """
    Apply EMA smoothing + deadzone hysteresis to raw `{t, x, y}` tracking samples
    so camera reframing glides smoothly like a fluid-head tripod operator.
    """
    if not samples:
        return []
    out: list[dict[str, float]] = []
    sx = float(samples[0]["x"])
    sy = float(samples[0]["y"])
    out.append({**samples[0], "x": round(sx, 4), "y": round(sy, 4)})
    for pt in samples[1:]:
        tx, ty = float(pt["x"]), float(pt["y"])
        if math.hypot(tx - sx, ty - sy) >= deadzone:
            sx = sx + alpha * (tx - sx)
            sy = sy + alpha * (ty - sy)
        out.append({**pt, "x": round(sx, 4), "y": round(sy, 4)})
    return out


def track_subject_video(
    video_path: Path,
    *,
    max_samples: int = 24,
    alpha: float = 0.28,
    deadzone: float = 0.025,
) -> dict[str, Any]:
    """Sample speaker face track across the full video using OpenCV YuNet."""
    fallback = {
        "source": str(video_path),
        "cv2_tracked": False,
        "multi_speaker_detected": False,
        "sample_count": 0,
        "anchor": {"x": 0.5, "y": 0.36},
        "keyframes": [],
        "raw_motion_span": 0.0,
    }
    if not video_path.exists():
        return fallback
    try:
        import cv2
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            return fallback
        total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 24.0)
        vw = max(1, int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)))
        vh = max(1, int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
        sw = 480
        sh = max(160, int(round(vh * sw / vw)))
        det = cv2.FaceDetectorYN.create(str(YUNET_MODEL), "", (sw, sh), score_threshold=0.55) if YUNET_MODEL.exists() else None
        if det is None:
            cap.release()
            return fallback

        step = max(1, total // max(1, max_samples))
        raw: list[dict[str, float]] = []
        multi_hits = 0
        for idx in range(0, total, step):
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            small = cv2.resize(frame, (sw, sh), interpolation=cv2.INTER_AREA)
            _, faces = det.detect(small)
            if faces is None or len(faces) == 0:
                continue
            if len(faces) >= 2:
                multi_hits += 1
            best = max(faces, key=lambda f: f[2] * f[3])
            cx = float((best[0] + best[2] * 0.5) / sw)
            cy = float((best[1] + best[3] * 0.38) / sh)
            raw.append({
                "t": round(idx / max(1.0, fps), 2),
                "x": round(max(0.05, min(0.95, cx)), 4),
                "y": round(max(0.08, min(0.82, cy)), 4),
                "w": round(float(best[2] / sw), 4),
                "h": round(float(best[3] / sh), 4),
            })
        cap.release()
        if not raw:
            return fallback
        smoothed = smooth_keyframes(raw, alpha=alpha, deadzone=deadzone)
        xs = [p["x"] for p in smoothed]
        ys = [p["y"] for p in smoothed]
        span = round(max(max(xs) - min(xs), max(ys) - min(ys)), 4)
        return {
            "source": str(video_path),
            "cv2_tracked": True,
            "multi_speaker_detected": multi_hits >= 2,
            "sample_count": len(smoothed),
            "anchor": {"x": round(sum(xs) / len(xs), 4), "y": round(sum(ys) / len(ys), 4)},
            "keyframes": smoothed,
            "raw_motion_span": span,
        }
    except Exception:
        return fallback


def _boxes_overlap(a: list[float], b: list[float]) -> bool:
    return not (a[2] <= b[0] or a[0] >= b[2] or a[3] <= b[1] or a[1] >= b[3])


def _nudge_box_below(box: list[float], obstacle: list[float], max_y: float = 0.86, pad: float = 0.02) -> list[float]:
    h = box[3] - box[1]
    ny1 = min(max_y - h, obstacle[3] + pad)
    return [box[0], round(max(0.0, ny1), 3), box[2], round(min(1.0, max(0.0, ny1) + h), 3)]


def solve_safe_zones(
    aspect: str,
    *,
    face_box: dict[str, float] | None = None,
    protect_top_badge: bool = False,
    caption_placement: str = "safe_bottom",
    has_broll_card: bool = False,
) -> dict[str, Any]:
    """
    Deterministic non-overlapping layout solver for `{top_badge, chapter_pill, face,
    broll_card, captions, platform_ui}` in normalized [0..1] coordinates.
    """
    is_vert = aspect == "9:16"
    top_badge = [0.15, 0.0, 0.85, 0.08] if protect_top_badge else None

    if face_box and all(k in face_box for k in ("x", "y", "w", "h")):
        f_rect = [
            round(max(0.0, float(face_box["x"]) - 0.02), 3),
            round(max(0.0, float(face_box["y"]) - 0.03), 3),
            round(min(1.0, float(face_box["x"]) + float(face_box["w"]) + 0.02), 3),
            round(min(1.0, float(face_box["y"]) + float(face_box["h"]) + 0.04), 3),
        ]
    else:
        f_rect = [0.30, 0.22, 0.70, 0.50] if is_vert else [0.36, 0.16, 0.64, 0.52]

    # Candidate rectangles
    cap_h = 0.11 if is_vert else 0.13
    if caption_placement in ("top_banner", "above_head"):
        cap_rect = [0.08, 0.10 if protect_top_badge else 0.05, 0.92, (0.10 if protect_top_badge else 0.05) + cap_h]
    elif caption_placement == "chin_track" and face_box:
        cy = min(0.75, f_rect[3] + 0.04)
        cap_rect = [0.08, round(cy, 3), 0.92, round(min(0.86, cy + cap_h), 3)]
    elif caption_placement == "left_stack":
        cap_rect = [0.06, 0.45, 0.42, 0.74]
    elif caption_placement == "right_stack":
        cap_rect = [0.54, 0.45, 0.83, 0.74]
    else:
        cap_y = 0.70 if is_vert else 0.75
        cap_rect = [0.08, cap_y, 0.83 if is_vert else 0.92, round(cap_y + cap_h, 3)]

    chap_rect = [0.06, 0.135 if protect_top_badge else 0.095, 0.78, 0.215 if protect_top_badge else 0.175]
    broll_rect = [0.10, 0.50, 0.82, 0.68] if (has_broll_card and is_vert) else ([0.62, 0.22, 0.94, 0.66] if has_broll_card else None)

    adjustments: list[str] = []
    collisions: list[str] = []

    # Resolve top-badge / chapter pill collisions
    if top_badge and _boxes_overlap(chap_rect, top_badge):
        chap_rect = _nudge_box_below(chap_rect, top_badge, max_y=0.35)
        adjustments.append("Nudged chapter pill below top burned-in badge.")

    # Resolve caption vs face collision
    if _boxes_overlap(cap_rect, f_rect) and caption_placement != "behind_actor":
        if caption_placement in ("top_banner", "above_head"):
            above_y = max(0.09 if protect_top_badge else 0.03, f_rect[1] - cap_h - 0.02)
            cap_rect = [cap_rect[0], round(above_y, 3), cap_rect[2], round(above_y + cap_h, 3)]
            adjustments.append("Moved top/above-head caption clear of speaker head.")
        else:
            cap_rect = _nudge_box_below(cap_rect, f_rect, max_y=0.86 if is_vert else 0.89)
            adjustments.append("Nudged caption below speaker face box.")

    # Resolve B-roll card vs caption collision
    if broll_rect and _boxes_overlap(broll_rect, cap_rect):
        broll_h = broll_rect[3] - broll_rect[1]
        ny2 = max(0.28, cap_rect[1] - 0.02)
        broll_rect = [broll_rect[0], round(max(0.18, ny2 - broll_h), 3), broll_rect[2], round(ny2, 3)]
        adjustments.append("Lifted B-roll card above caption safe band.")

    # Check residual collisions with platform UI
    ui_zones = PLATFORM_UI_ZONES.get(aspect, [])
    for z in ui_zones:
        if z["name"] == "top_status_bar":
            continue
        if _boxes_overlap(cap_rect, z["box"]):
            collisions.append(f"caption overlaps {z['name']}")
        if broll_rect and _boxes_overlap(broll_rect, z["box"]):
            collisions.append(f"broll_card overlaps {z['name']}")

    if _boxes_overlap(cap_rect, f_rect) and caption_placement != "behind_actor":
        collisions.append("caption overlaps face_box")
    if top_badge and _boxes_overlap(chap_rect, top_badge):
        collisions.append("chapter_pill overlaps top_badge")

    return {
        "aspect": aspect,
        "safe": len(collisions) == 0,
        "collisions": collisions,
        "adjustments": adjustments,
        "boxes": {
            "top_badge": top_badge,
            "face": f_rect,
            "chapter_pill": chap_rect,
            "captions": cap_rect,
            "broll_card": broll_rect,
        },
        "platform_ui_zones": ui_zones,
    }


def build_reframe_plan(
    src_w: int,
    src_h: int,
    anchor: dict[str, float],
    aspects: list[str] | None = None,
    *,
    face_box: dict[str, float] | None = None,
    protect_top_badge: bool = False,
    caption_placement: str = "safe_bottom",
) -> dict[str, Any]:
    """Build crop windows & safe-zone layouts for 9:16, 1:1, and 16:9 from ONE storyboard."""
    targets = aspects or ["9:16", "1:1", "16:9"]
    aspect_ratios = {"9:16": 9 / 16, "1:1": 1.0, "16:9": 16 / 9}
    src_ar = src_w / max(1, src_h)
    ax, ay = float(anchor.get("x", 0.5)), 0.0 if protect_top_badge else float(anchor.get("y", 0.38))

    out: dict[str, Any] = {}
    for asp in targets:
        t_ar = aspect_ratios.get(asp)
        if not t_ar:
            continue
        if abs(src_ar - t_ar) < 0.04:
            cw, ch, cx, cy = src_w, src_h, 0, 0
            crop_mode = "native_no_crop"
        elif src_ar > t_ar:
            # Source wider -> crop sides centered around speaker x
            ch = src_h
            cw = max(2, int(round(src_h * t_ar)))
            cx = int(max(0, min(src_w - cw, ax * src_w - cw * 0.5)))
            cy = 0
            crop_mode = "horizontal_follow_crop"
        else:
            # Source taller -> crop vertically protecting top badge or tracking y
            cw = src_w
            ch = max(2, int(round(src_w / t_ar)))
            cx = 0
            cy = 0 if protect_top_badge else int(max(0, min(src_h - ch, ay * src_h - ch * 0.38)))
            crop_mode = "vertical_protect_top" if protect_top_badge else "vertical_follow_crop"

        out[asp] = {
            "crop_mode": crop_mode,
            "crop_px": {"x": cx, "y": cy, "w": cw, "h": ch},
            "ffmpeg_crop": f"crop={cw}:{ch}:{cx}:{cy}",
            "caption_max_words": 3 if asp == "9:16" else (5 if asp == "1:1" else 7),
            "safe_zones": solve_safe_zones(
                asp,
                face_box=face_box,
                protect_top_badge=protect_top_badge,
                caption_placement=caption_placement,
            ),
        }
    return out


def suggest_stillness_beats(storyboard: list[dict[str, Any]]) -> list[str]:
    """Identify beats where holding a calm locked frame creates stronger authority."""
    return [
        str(b["id"]) for b in storyboard
        if b.get("role") in ("proof", "offer", "cta") or (b.get("camera") or {}).get("style") == "calm_tripod"
    ]


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio v8.3 — Smooth Tracking, Safe-Zones & Multi-Aspect Reframe.")
    ap.add_argument("--video", required=True)
    ap.add_argument("--aspects", default="9:16,1:1,16:9")
    ap.add_argument("--placement", default="safe_bottom")
    ap.add_argument("--protect-top", action="store_true")
    ap.add_argument("--out", default="")
    args = ap.parse_args()

    vp = Path(args.video)
    track = track_subject_video(vp)
    asp_list = [a.strip() for a in args.aspects.split(",") if a.strip()]
    reframe = build_reframe_plan(
        1080, 1920, track["anchor"], asp_list,
        protect_top_badge=args.protect_top,
        caption_placement=args.placement,
    )
    res = {"tracking": track, "reframe_plan": reframe}
    if args.out:
        op = Path(args.out)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()

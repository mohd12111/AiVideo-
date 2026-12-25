#!/usr/bin/env python3
"""
Cinematography Analysis & 0-100 Score Engine (zero AI tokens, 100% local, OpenCV + NumPy).
Scores ANY video across 9 real camera & framing dimensions:
  Lighting (15) | Exposure (12) | Composition (12) | Rule of Thirds (10)
  Headroom (10) | Eye Line (10) | Color Harmony (10) | Focus/Sharpness (13) | Camera Shake (8)

Outputs:
  - Weighted score out of 100 + prioritized top improvements
  - cine_score.json + CINEMATOGRAPHY_REPORT.md
  - Annotated overlay PNG (Rule-of-Thirds grid, eye-line guide, headroom band, face box & score!)

Usage:
  python ovs.py cine-score --video clip.mp4 --out-dir cine_qa
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
YUNET_MODEL = ROOT / "assets" / "models" / "face_detection_yunet_2023mar.onnx"


def _clamp(v: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, v))


def analyze_cinematography(video: Path, out_dir: Path) -> dict:
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {video}")
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
    step = max(1, total // 10)
    det = cv2.FaceDetectorYN.create(str(YUNET_MODEL), "", (w, h), 0.52) if YUNET_MODEL.exists() else None

    l_scores, e_scores, c_scores, t_scores, hr_scores, el_scores, ch_scores, f_scores = [], [], [], [], [], [], [], []
    shake_vals = []
    best_frame = None
    best_face = None
    tips: dict[str, str] = {}
    max_hi_clip = 0.0

    for idx in range(0, total, step):
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok or frame is None:
            continue
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        hsv = cv2.cvtColor(frame, cv2.COLOR_BGR2HSV)

        # Measure real frame-to-frame camera shake against adjacent frame (NOT 3 seconds away!)
        ok_n, frame_n = cap.read()
        if ok_n and frame_n is not None:
            sw_s, sh_s = 320, max(120, int(320 * h / max(1, w)))
            g1 = np.float32(cv2.resize(gray, (sw_s, sh_s)))
            g2 = np.float32(cv2.resize(cv2.cvtColor(frame_n, cv2.COLOR_BGR2GRAY), (sw_s, sh_s)))
            shift, resp = cv2.phaseCorrelate(g1, g2)
            if resp > 0.25:
                shake_vals.append(float(np.hypot(shift[0], shift[1])))

        # 1. Lighting (contrast spread / dynamic range)
        p10, p90 = float(np.percentile(gray, 10)), float(np.percentile(gray, 90))
        dr = p90 - p10
        l_sc = _clamp(100.0 - abs(dr - 135.0) * 0.65)
        l_scores.append(l_sc)
        if dr < 75:
            tips["lighting"] = "Flat lighting: add a soft side window or key light at 45 degrees for depth."

        # 2. Exposure (clipped highlights & crushed shadows)
        hi_clip = float(np.mean(gray > 245))
        max_hi_clip = max(max_hi_clip, hi_clip)
        lo_crush = float(np.mean(gray < 12))
        mid = float(np.mean(gray))
        e_sc = _clamp(100.0 - (hi_clip + lo_crush) * 260.0 - abs(mid - 120.0) * 0.35)
        e_scores.append(e_sc)
        if hi_clip > 0.08:
            tips["exposure"] = f"Highlights clipped (up to {max_hi_clip*100:.0f}%): lower exposure/EV or enable --fix-exposure."
        elif mid < 72 and "exposure" not in tips:
            tips["exposure"] = "Underexposed shot: raise brightness or enable --fix-exposure in polish."

        # 3. Color Harmony (hue concentration vs muddy clash)
        sat_mask = hsv[:, :, 1] > 45
        if np.any(sat_mask):
            hist = cv2.calcHist([hsv], [0], sat_mask.astype(np.uint8), [18], [0, 180]).flatten()
            hist = hist / max(1.0, hist.sum())
            top2 = float(np.sort(hist)[-2:].sum())
            ch_sc = _clamp(45.0 + top2 * 70.0)
        else:
            ch_sc = 82.0
        ch_scores.append(ch_sc)
        if ch_sc < 68:
            tips["color"] = "Mixed color casts: unify shots with 'ovs.py color-match' or a balanced .cube LUT."

        # 4. Focus / Sharpness
        sharp = float(cv2.Laplacian(gray, cv2.CV_64F).var())
        f_sc = _clamp(sharp / 1.4 if sharp < 140 else 100.0)
        face_box = None
        if det is not None:
            _, faces = det.detect(frame)
            if faces is not None and len(faces) > 0:
                best = max(faces, key=lambda f: f[2] * f[3])
                fx, fy, fw, fh = [int(v) for v in best[:4]]
                face_box = (max(0, fx), max(0, fy), min(w - max(0, fx), fw), min(h - max(0, fy), fh))
                crop_g = gray[face_box[1]:face_box[1]+face_box[3], face_box[0]:face_box[0]+face_box[2]]
                if crop_g.size > 400:
                    f_sharp = float(cv2.Laplacian(crop_g, cv2.CV_64F).var())
                    f_sc = _clamp(f_sharp * 1.15)
                    if f_sharp < 45:
                        tips["focus"] = "Soft focus on speaker face: tap-hold to lock focus or run 'ovs.py actor-restore'."

        f_scores.append(f_sc)

        # 5. Composition, Rule of Thirds, Headroom, Eye Line
        gx, gy = cv2.Sobel(gray, cv2.CV_32F, 1, 0), cv2.Sobel(gray, cv2.CV_32F, 0, 1)
        mag = cv2.magnitude(gx, gy)
        left_e, right_e = float(mag[:, :w//2].mean()), float(mag[:, w//2:].mean())
        bal = 1.0 - abs(left_e - right_e) / max(1e-3, left_e + right_e)
        c_scores.append(_clamp(45.0 + bal * 60.0))

        if face_box:
            fx, fy, fw, fh = face_box
            cx_n, cy_n = (fx + fw / 2.0) / w, (fy + fh * 0.40) / h
            # Distance to nearest Rule-of-Thirds intersection
            thirds = [(1/3, 1/3), (2/3, 1/3), (1/3, 2/3), (2/3, 2/3)]
            dist = min(float(np.hypot(cx_n - tx, cy_n - ty)) for tx, ty in thirds)
            t_scores.append(_clamp(100.0 - dist * 170.0))
            headroom_pct = (fy / h) * 100.0
            hr_scores.append(_clamp(100.0 - abs(headroom_pct - 12.0) * 4.5))
            if headroom_pct < 4.5:
                tips["headroom"] = f"Tight headroom ({headroom_pct:.1f}%): tilt slightly up or step back for breathing room."
            elif headroom_pct > 26.0:
                tips["headroom"] = f"Excess headroom ({headroom_pct:.1f}%): raise frame slightly toward the upper third."
            eye_pct = ((fy + fh * 0.36) / h) * 100.0
            el_scores.append(_clamp(100.0 - abs(eye_pct - 33.3) * 3.0))
            if eye_pct > 48.0:
                tips["eyeline"] = f"Eye line sits low ({eye_pct:.0f}% height): raise camera closer to eye level."
        else:
            t_scores.append(75.0)
            hr_scores.append(80.0)
            el_scores.append(80.0)

        if best_frame is None and (face_box is not None or idx >= total // 3):
            best_frame = frame.copy()
            best_face = face_box

    cap.release()
    avg_shake = float(np.mean(shake_vals)) if shake_vals else 0.0
    sh_sc = _clamp(100.0 - avg_shake * 14.0)
    if avg_shake > 2.0:
        tips["shake"] = f"Camera shake detected ({avg_shake:.1f} px/frame): enable '--stabilize' (vid.stab two-pass)."

    sub = {
        "lighting":       round(float(np.mean(l_scores)) if l_scores else 70.0, 1),
        "exposure":       round(float(np.mean(e_scores)) if e_scores else 70.0, 1),
        "composition":    round(float(np.mean(c_scores)) if c_scores else 70.0, 1),
        "rule_of_thirds": round(float(np.mean(t_scores)) if t_scores else 70.0, 1),
        "headroom":       round(float(np.mean(hr_scores)) if hr_scores else 70.0, 1),
        "eye_line":       round(float(np.mean(el_scores)) if el_scores else 70.0, 1),
        "color_harmony":  round(float(np.mean(ch_scores)) if ch_scores else 70.0, 1),
        "focus":          round(float(np.mean(f_scores)) if f_scores else 70.0, 1),
        "camera_shake":   round(sh_sc, 1),
    }
    weights = {"lighting": 0.15, "exposure": 0.12, "composition": 0.12, "rule_of_thirds": 0.10, "headroom": 0.10, "eye_line": 0.10, "color_harmony": 0.10, "focus": 0.13, "camera_shake": 0.08}
    total_score = int(round(sum(sub[k] * weights[k] for k in weights)))

    out_dir.mkdir(parents=True, exist_ok=True)
    overlay_png = out_dir / "CINE_SCORE_OVERLAY.png"
    if best_frame is not None:
        ov = best_frame.copy()
        sc = max(1, min(w, h) // 540)
        # Rule-of-Thirds lines
        for frac in (1/3, 2/3):
            cv2.line(ov, (int(w * frac), 0), (int(w * frac), h), (255, 255, 255), sc)
            cv2.line(ov, (0, int(h * frac)), (w, int(h * frac)), (255, 255, 255), sc)
        # Highlight upper-third eye-line
        cv2.line(ov, (0, int(h / 3)), (w, int(h / 3)), (106, 201, 245), sc * 2)
        if best_face:
            fx, fy, fw, fh = best_face
            cv2.rectangle(ov, (fx, fy), (fx + fw, fy + fh), (120, 245, 160), sc * 2)
        # Top badge
        bar_h = int(h * 0.09)
        cv2.rectangle(ov, (0, 0), (w, bar_h), (12, 15, 20), -1)
        fs = max(0.8, min(w, h) / 620.0)
        col = (120, 245, 160) if total_score >= 82 else ((106, 201, 245) if total_score >= 68 else (120, 120, 255))
        cv2.putText(ov, f"CINEMATOGRAPHY SCORE: {total_score}/100", (int(w * 0.04), int(bar_h * 0.66)), cv2.FONT_HERSHEY_SIMPLEX, fs, col, max(2, sc * 2))
        cv2.imwrite(str(overlay_png), cv2.resize(ov, (min(1080, w), int(h * min(1080, w) / w))))

    tip_list = list(tips.values())[:5] or ["Strong framing, lighting, and stability — ready for 4K delivery!"]
    res = {
        "video": str(video),
        "score_100": total_score,
        "sub_scores": sub,
        "improvements": tip_list,
        "overlay_png": str(overlay_png) if best_frame is not None else "",
    }
    (out_dir / "cine_score.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    md = [
        f"# Cinematography Analysis — `{video.name}`",
        f"## Overall Score: **{total_score} / 100**",
        "",
        "| Dimension | Score | Weight |",
        "| --- | --- | --- |",
    ] + [f"| {k.replace('_', ' ').title()} | **{v}** / 100 | {int(weights[k]*100)}% |" for k, v in sub.items()] + [
        "", "## Recommended Improvements",
    ] + [f"- {t}" for t in tip_list]
    (out_dir / "CINEMATOGRAPHY_REPORT.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"CINE_SCORE_OK: {total_score}/100 | overlay={overlay_png.name} -> {out_dir / 'CINEMATOGRAPHY_REPORT.md'}")
    return res


def main() -> None:
    ap = argparse.ArgumentParser(description="Score cinematography (0-100) across 9 camera dimensions.")
    ap.add_argument("--video", required=True)
    ap.add_argument("--out-dir", required=True)
    args = ap.parse_args()
    analyze_cinematography(Path(args.video), Path(args.out_dir))


if __name__ == "__main__":
    main()

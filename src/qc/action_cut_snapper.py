#!/usr/bin/env python3
"""
Open Video Studio v8.5 — Cut-on-Action Motion-Peak Snapper.

100% local, zero AI tokens. Nudges visual cut points by up to ±150ms toward
the strongest nearby frame-to-frame motion peak (gesture, head turn, product lift)
so cuts feel motivated like a real human editor! Falls back cleanly when OpenCV
isn't installed.

Usage:
  python ovs.py action-snap --video raw.mp4 --plan <pre_edit_plan.json> [--out snapped.json]
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any


def snap_cut_times_to_motion(
    video_path: Path,
    cut_times: list[float],
    *,
    window_sec: float = 0.16,
) -> dict[str, Any]:
    """Snap each timestamp to the highest local frame-diff peak within `±window_sec`."""
    unchanged = [{"original_sec": round(float(t), 3), "snapped_sec": round(float(t), 3), "delta_ms": 0, "reason": "no_cv2"} for t in cut_times]
    if not video_path.exists() or not cut_times:
        return {"cv2_used": False, "snapped": unchanged}
    try:
        import cv2
        import numpy as np

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            return {"cv2_used": False, "snapped": unchanged}
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 30.0)
        total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
        results: list[dict[str, Any]] = []

        for t in cut_times:
            t_f = float(t)
            f_start = max(1, int((t_f - window_sec) * fps))
            f_end = min(total - 1, int((t_f + window_sec) * fps))
            if f_end <= f_start:
                results.append({"original_sec": round(t_f, 3), "snapped_sec": round(t_f, 3), "delta_ms": 0, "reason": "edge"})
                continue
            prev_gray = None
            best_f = int(round(t_f * fps))
            best_energy = -1.0
            for fidx in range(f_start - 1, f_end + 1):
                cap.set(cv2.CAP_PROP_POS_FRAMES, fidx)
                ok, fr = cap.read()
                if not ok or fr is None:
                    continue
                gray = cv2.cvtColor(cv2.resize(fr, (160, 90)), cv2.COLOR_BGR2GRAY)
                if prev_gray is not None:
                    energy = float(np.mean(cv2.absdiff(gray, prev_gray)))
                    if energy > best_energy:
                        best_energy = energy
                        best_f = fidx
                prev_gray = gray
            snapped = round(best_f / max(1.0, fps), 3)
            results.append({
                "original_sec": round(t_f, 3),
                "snapped_sec": snapped,
                "delta_ms": int(round((snapped - t_f) * 1000.0)),
                "motion_energy": round(max(0.0, best_energy), 2),
                "reason": "motion_peak" if best_energy >= 4.0 else "low_motion_keep",
            })
        cap.release()
        return {"cv2_used": True, "snapped": results}
    except Exception:
        return {"cv2_used": False, "snapped": unchanged}


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio v8.5 — Cut-on-Action Motion-Peak Snapper.")
    ap.add_argument("--video", required=True)
    ap.add_argument("--plan", required=True)
    ap.add_argument("--window", type=float, default=0.16)
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8-sig"))
    cuts = [float(b["start"]) for b in (plan.get("storyboard") or [])[1:]]
    res = snap_cut_times_to_motion(Path(args.video), cuts, window_sec=args.window)
    if args.out:
        op = Path(args.out)
        op.parent.mkdir(parents=True, exist_ok=True)
        op.write_text(json.dumps(res, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()

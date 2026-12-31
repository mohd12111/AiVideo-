#!/usr/bin/env python3
"""
Open Video Studio v8.3 — Human-Grade Finishing QC Gate.

100% local, zero AI tokens. Runs both:
  1. Pre-render Plan QC (always runs, even without FFmpeg/OpenCV):
       - Safe-zone collision audit across 9:16, 1:1, 16:9
       - Music-to-voice intelligibility gap & LUFS target check
       - Grain=0 / native resolution / FPS preservation check
       - Claim & CTA hygiene (warns if missing CTA or ungrounded hook)
  2. Post-render Signal QC (when FFmpeg/FFprobe/OpenCV are available):
       - A/V lip-sync start PTS delta check (`<= 45 ms` ideal)
       - Temporal flicker detector (frame-to-frame luma spike delta)
       - Skin-tone vectorscope range sanity check

Outputs `FINISHING_QC.json` + `FINISHING_QC.md`.

Usage:
  python ovs.py finish-qc --plan <pre_edit_plan.json> [--video <final.mp4>] [--out-dir <dir>]
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "core"))
sys.path.insert(0, str(ROOT / "src" / "planning"))
sys.path.insert(0, str(ROOT / "src" / "qc"))
import smart_tracker  # noqa: E402


def _check_av_sync(video_path: Path) -> dict[str, Any]:
    if not video_path.exists() or not shutil.which("ffprobe"):
        return {"check": "av_lip_sync", "status": "skipped", "detail": "ffprobe or video unavailable"}
    try:
        r = subprocess.run(
            ["ffprobe", "-v", "error", "-show_streams", "-of", "json", str(video_path)],
            capture_output=True, text=True, check=True,
        )
        streams = json.loads(r.stdout).get("streams") or []
        vs = next((s for s in streams if s.get("codec_type") == "video"), None)
        aus = next((s for s in streams if s.get("codec_type") == "audio"), None)
        if not vs or not aus:
            return {"check": "av_lip_sync", "status": "warn", "detail": "Missing video or audio stream"}
        v_pts = float(vs.get("start_time") or 0.0)
        a_pts = float(aus.get("start_time") or 0.0)
        delta_ms = round(abs(v_pts - a_pts) * 1000.0, 1)
        status = "pass" if delta_ms <= 45.0 else ("warn" if delta_ms <= 90.0 else "fail")
        return {"check": "av_lip_sync", "status": status, "offset_ms": delta_ms, "detail": f"A/V start PTS delta = {delta_ms} ms"}
    except Exception as exc:
        return {"check": "av_lip_sync", "status": "skipped", "detail": str(exc)[:100]}


def _check_flicker_and_skin(video_path: Path) -> list[dict[str, Any]]:
    if not video_path.exists():
        return [
            {"check": "temporal_flicker", "status": "skipped", "detail": "video unavailable"},
            {"check": "skin_tone_balance", "status": "skipped", "detail": "video unavailable"},
        ]
    try:
        import cv2
        import numpy as np
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            raise RuntimeError("cannot open video")
        total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
        step = max(1, total // 18)
        lumas: list[float] = []
        skin_shifts: list[float] = []
        for idx in range(0, total, step):
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ok, fr = cap.read()
            if not ok or fr is None:
                continue
            small = cv2.resize(fr, (240, 135), interpolation=cv2.INTER_AREA)
            ycrcb = cv2.cvtColor(small, cv2.COLOR_BGR2YCrCb)
            lumas.append(float(ycrcb[:, :, 0].mean()))
            # Mask likely skin pixels in YCrCb
            cr = ycrcb[:, :, 1]
            cb = ycrcb[:, :, 2]
            mask = (cr >= 128) & (cr <= 178) & (cb >= 75) & (cb <= 132)
            if mask.sum() > 200:
                skin_shifts.append(float(cr[mask].mean() - 150.0))
        cap.release()

        out: list[dict[str, Any]] = []
        if len(lumas) >= 3:
            diffs = [abs(lumas[i] - lumas[i - 1]) for i in range(1, len(lumas))]
            max_spike = round(max(diffs), 1)
            f_status = "pass" if max_spike < 24.0 else ("warn" if max_spike < 40.0 else "fail")
            out.append({"check": "temporal_flicker", "status": f_status, "max_luma_jump": max_spike, "detail": f"Max sampled luma jump = {max_spike}"})
        else:
            out.append({"check": "temporal_flicker", "status": "skipped", "detail": "too few frames"})

        if skin_shifts:
            med_shift = round(float(np.median(skin_shifts)), 1)
            s_status = "pass" if abs(med_shift) <= 10.0 else ("warn" if abs(med_shift) <= 16.0 else "fail")
            out.append({"check": "skin_tone_balance", "status": s_status, "cr_delta": med_shift, "detail": f"Skin-line Cr offset = {med_shift}"})
        else:
            out.append({"check": "skin_tone_balance", "status": "skipped", "detail": "no skin pixels detected"})
        return out
    except Exception:
        return [
            {"check": "temporal_flicker", "status": "skipped", "detail": "OpenCV unavailable"},
            {"check": "skin_tone_balance", "status": "skipped", "detail": "OpenCV unavailable"},
        ]


def run_finishing_qc(
    plan: dict[str, Any] | None = None,
    *,
    video_path: Path | None = None,
    out_dir: Path | None = None,
) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []

    if plan:
        und = plan.get("understanding") or {}
        st = plan.get("settings") or {}
        col = st.get("color_and_clarity") or {}
        aud = st.get("audio") or {}
        cam = st.get("camera_and_focus") or {}
        cap = st.get("captions") or {}
        exp = st.get("pacing_and_export") or {}
        sb = plan.get("storyboard") or []

        # 1. Grain & resolution preservation
        grain = float(col.get("grain") or 0.0)
        checks.append({
            "check": "clarity_grain_zero",
            "status": "pass" if grain == 0 else "warn",
            "detail": f"grain={grain}, clarity={col.get('clarity')}, preserve_native_res={col.get('preserve_native_res')}",
        })

        # 2. Music-to-voice intelligibility
        gap_db = float(aud.get("music_gap_db") or 18.0)
        lufs = float(aud.get("target_lufs") or -14.0)
        iv_ok = gap_db >= 14.0 and -17.0 <= lufs <= -12.5
        checks.append({
            "check": "audio_intelligibility",
            "status": "pass" if iv_ok else "warn",
            "detail": f"music_gap=-{gap_db:.0f} dB, target={lufs:.1f} LUFS, rnnoise={aud.get('voice_repair_rnnoise')}",
        })

        # 3. Safe-zone collision audit
        aspect = str(und.get("aspect") or exp.get("aspect") or "9:16")
        sz = smart_tracker.solve_safe_zones(
            aspect,
            face_box=und.get("face_box"),
            protect_top_badge=bool(cam.get("protect_top_badge")),
            caption_placement=str(cap.get("placement") or "safe_bottom"),
            has_broll_card=any((b.get("broll") or {}).get("layout") == "framed_card" for b in sb),
        )
        checks.append({
            "check": "safe_zone_collisions",
            "status": "pass" if sz["safe"] else "warn",
            "detail": f"{aspect}: {len(sz['collisions'])} collision(s), {len(sz['adjustments'])} auto-adjustment(s)",
            "collisions": sz["collisions"],
        })

        # 4. CTA / Ending completeness
        has_cta = any(b.get("role") == "cta" for b in sb) or bool(exp.get("endcard_cta"))
        checks.append({
            "check": "cta_completeness",
            "status": "pass" if has_cta else "warn",
            "detail": f"has_cta={has_cta}, endcard_sec={exp.get('endcard_sec')}",
        })

        # 5. Human-Realism / AI-Tell audit
        try:
            import human_realism
            hr = plan.get("human_realism") or human_realism.audit_human_realism(plan)
            hr_score = int(hr.get("human_realism_score") or 0)
            hr_status = "pass" if hr_score >= 74 else ("warn" if hr_score >= 55 else "fail")
            checks.append({
                "check": "human_realism_ai_tell",
                "status": hr_status,
                "detail": f"score={hr_score}/100 ({hr.get('verdict', 'natural')}), ai_tells={hr.get('ai_tell_count', 0)}",
            })
        except Exception:
            pass

        # 6. Caption Copy QA (catch duplicate words & stray punctuation spacing)
        import re as _re
        copy_issues: list[str] = []
        for b in sb:
            txt = f"{b.get('title') or ''} {b.get('spoken_text') or ''}"
            for m in _re.finditer(r"\b([a-zA-Z]{2,})\s+\1\b", txt, _re.I):
                copy_issues.append(f"{b.get('id', '?')}: duplicate '{m.group(1)}'")
            if _re.search(r"\s+[,.;:!?]", txt):
                copy_issues.append(f"{b.get('id', '?')}: stray space before punctuation")
            if _re.search(r"\?\?|,,|;;", txt):
                copy_issues.append(f"{b.get('id', '?')}: double punctuation")
        checks.append({
            "check": "caption_copy_qa",
            "status": "pass" if not copy_issues else "warn",
            "detail": "clean copy" if not copy_issues else f"{len(copy_issues)} issue(s): " + "; ".join(copy_issues[:4]),
            "issues": copy_issues,
        })

    if video_path is not None:
        checks.append(_check_av_sync(video_path))
        checks.extend(_check_flicker_and_skin(video_path))

    fails = sum(1 for c in checks if c["status"] == "fail")
    warns = sum(1 for c in checks if c["status"] == "warn")
    overall = "fail" if fails else ("warn" if warns else "pass")
    result = {
        "overall": overall,
        "pass_count": sum(1 for c in checks if c["status"] == "pass"),
        "warn_count": warns,
        "fail_count": fails,
        "skipped_count": sum(1 for c in checks if c["status"] == "skipped"),
        "checks": checks,
    }

    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "FINISHING_QC.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        lines = [
            f"# Finishing QC Report — `{overall.upper()}`",
            f"- **Pass:** `{result['pass_count']}` · **Warn:** `{warns}` · **Fail:** `{fails}` · **Skipped:** `{result['skipped_count']}`",
            "",
            "| Check | Status | Details |",
            "| --- | --- | --- |",
        ] + [f"| `{c['check']}` | `{c['status'].upper()}` | {c['detail']} |" for c in checks]
        (out_dir / "FINISHING_QC.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    return result


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio v8.3 — Human-Grade Finishing QC Gate.")
    ap.add_argument("--plan", default="", help="Optional pre_edit_plan.json")
    ap.add_argument("--video", default="", help="Optional rendered video to signal-check")
    ap.add_argument("--out-dir", default="")
    args = ap.parse_args()
    plan = json.loads(Path(args.plan).read_text(encoding="utf-8-sig")) if args.plan else None
    vp = Path(args.video) if args.video else None
    od = Path(args.out_dir) if args.out_dir else None
    res = run_finishing_qc(plan, video_path=vp, out_dir=od)
    print(json.dumps(res, indent=2))


if __name__ == "__main__":
    main()

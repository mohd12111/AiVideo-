#!/usr/bin/env python3
"""
Open Video Studio v6.0.0 — Client Video Self-Learning Style Engine (100% local, zero tokens).
Analyzes one or more client reference videos stored in `clients/<client>/assets/style_references/`
to extract REAL visual, pacing, transition, sharpness, and audio signals:
  - Color mood (warmth, saturation, contrast, brightness) -> best matching .cube LUT
  - Editing pacing (scene cuts, avg shot length, cuts/min) -> fast_reel / dynamic / calm_doc
  - Transition feel (hard cuts vs soft dissolves) -> transition preset recommendation
  - Sharpness baseline (Laplacian) -> safe CAS clarity value (0.08 - 0.22)
  - Audio target (LUFS, peak dBFS, optional BPM via librosa)

Saves the resulting profile to `clients/<client>/learned_style.json` (gitignored, strictly local)
so every future video for that client automatically aligns with the client's style!
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "core"))
from paths import CLIENTS_DIR, safe_slug  # noqa: E402

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".avi", ".webm", ".m4v"}


def style_ref_dir(client: str) -> Path:
    return CLIENTS_DIR / safe_slug(client) / "assets" / "style_references"


def learned_style_path(client: str) -> Path:
    return CLIENTS_DIR / safe_slug(client) / "learned_style.json"


def load_learned_style(client: str) -> dict[str, Any]:
    p = learned_style_path(client)
    if not p.exists():
        return {}
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except Exception:
        return {}


def list_style_refs(client: str) -> list[dict[str, Any]]:
    d = style_ref_dir(client)
    if not d.exists():
        return []
    out = []
    for f in sorted(d.iterdir()):
        if f.is_file() and f.suffix.lower() in VIDEO_EXTS:
            out.append({
                "name": f.name,
                "size": f.stat().st_size,
                "rel": f.relative_to(ROOT).as_posix(),
                "mtime": int(f.stat().st_mtime),
            })
    return out


def _probe_audio_lufs(video: Path) -> tuple[float, float]:
    try:
        r = subprocess.run(
            ["ffmpeg", "-hide_banner", "-t", "90", "-i", str(video), "-af", "ebur128=peak=true", "-f", "null", "-"],
            capture_output=True, text=True, timeout=25,
        )
        i_vals = re.findall(r"\bI:\s*(-?[\d.]+)\s*LUFS", r.stderr)
        p_vals = re.findall(r"\bPeak:\s*(-?[\d.]+)\s*dBFS", r.stderr)
        lufs = float(i_vals[-1]) if i_vals else -14.0
        peak = float(p_vals[-1]) if p_vals else -1.5
        return round(lufs, 1), round(peak, 1)
    except Exception:
        return -14.0, -1.5


def _probe_bpm(video: Path) -> float | None:
    try:
        import librosa  # type: ignore
        raw = subprocess.run(
            ["ffmpeg", "-v", "error", "-t", "45", "-i", str(video), "-vn", "-ac", "1", "-ar", "22050", "-f", "f32le", "-"],
            capture_output=True, timeout=15,
        ).stdout
        if len(raw) < 22050 * 4 * 5:
            return None
        y = np.frombuffer(raw, dtype=np.float32)
        tempo, _ = librosa.beat.beat_track(y=y, sr=22050)
        val = float(np.atleast_1d(tempo)[0])
        return round(val, 1) if 40.0 <= val <= 210.0 else None
    except Exception:
        return None


def _pick_lut(warmth: float, contrast: float, sat: float, bright: float) -> str:
    if contrast > 68 and sat < 72:
        return "bleach_bypass.cube"
    if contrast > 65 and warmth < -6:
        return "teal_orange_cinema.cube"
    if warmth < -8:
        return "cool_industrial.cube"
    if warmth > 14 and bright > 118:
        return "golden_product.cube"
    if warmth > 10 and sat > 85:
        return "warm_commercial.cube"
    if warmth > 5 and contrast > 55:
        return "kodak_warm_print.cube"
    if contrast > 62:
        return "high_contrast_doc.cube"
    return "neutral_film_balance.cube"


def _analyze_one_video(video: Path) -> dict[str, Any]:
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {video.name}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
    duration = (total_frames / fps) if fps > 0 and total_frames > 0 else 0.0

    # Sample up to ~2 frames/sec (capped at 160 frames for fast analysis)
    step = max(1, int(round(fps * 0.5)))
    if total_frames > 0:
        step = max(step, total_frames // 160)

    warmths, sats, brights, contrasts, sharps = [], [], [], [], []
    prev_hist = None
    diffs: list[tuple[float, float]] = []
    cut_times: list[float] = []
    soft_cuts = 0
    hard_cuts = 0

    idx = 0
    while idx < max(total_frames, 1):
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok or frame is None:
            break
        small = cv2.resize(frame, (320, 180), interpolation=cv2.INTER_AREA)
        b_ch, g_ch, r_ch = cv2.split(small.astype(np.float32))
        warmths.append(float(np.mean(r_ch - b_ch)))
        hsv = cv2.cvtColor(small, cv2.COLOR_BGR2HSV)
        sats.append(float(np.mean(hsv[:, :, 1])))
        brights.append(float(np.mean(hsv[:, :, 2])))
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        contrasts.append(float(np.std(gray)))
        sharps.append(float(cv2.Laplacian(gray, cv2.CV_64F).var()))

        hist = cv2.calcHist([hsv], [0, 1], None, [16, 16], [0, 180, 0, 256])
        cv2.normalize(hist, hist)
        t_sec = idx / fps
        if prev_hist is not None:
            corr = float(cv2.compareHist(prev_hist, hist, cv2.HISTCMP_CORREL))
            dist = 1.0 - max(0.0, min(1.0, corr))
            diffs.append((t_sec, dist))
            if dist > 0.34:
                if not cut_times or (t_sec - cut_times[-1]) > 0.8:
                    cut_times.append(t_sec)
                    if dist > 0.58:
                        hard_cuts += 1
                    else:
                        soft_cuts += 1
        prev_hist = hist
        idx += step
    cap.release()

    if not brights:
        raise RuntimeError(f"No readable frames in: {video.name}")

    n_cuts = len(cut_times)
    dur_eff = max(duration, (idx / fps) if fps else 1.0, 1.0)
    avg_shot = dur_eff / max(1, n_cuts + 1)
    cuts_per_min = (n_cuts / dur_eff) * 60.0
    lufs, peak = _probe_audio_lufs(video)
    bpm = _probe_bpm(video)

    return {
        "file": video.name,
        "duration_sec": round(dur_eff, 1),
        "warmth": round(float(np.median(warmths)), 1),
        "saturation": round(float(np.median(sats)), 1),
        "brightness": round(float(np.median(brights)), 1),
        "contrast": round(float(np.median(contrasts)), 1),
        "sharpness": round(float(np.median(sharps)), 1),
        "cuts": n_cuts,
        "hard_cuts": hard_cuts,
        "soft_cuts": soft_cuts,
        "avg_shot_sec": round(avg_shot, 2),
        "cuts_per_min": round(cuts_per_min, 1),
        "lufs": lufs,
        "peak_dbfs": peak,
        "bpm": bpm,
    }


def learn_client_style(client: str, video_paths: list[Path] | None = None, custom_notes: str | None = None) -> dict[str, Any]:
    slug = safe_slug(client)
    if video_paths is None:
        rdir = style_ref_dir(slug)
        video_paths = sorted(p for p in rdir.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS) if rdir.exists() else []
    if not video_paths:
        raise FileNotFoundError(f"No reference videos found in clients/{slug}/assets/style_references/.")

    stats = [_analyze_one_video(vp) for vp in video_paths]
    warmth = round(float(np.mean([s["warmth"] for s in stats])), 1)
    sat = round(float(np.mean([s["saturation"] for s in stats])), 1)
    bright = round(float(np.mean([s["brightness"] for s in stats])), 1)
    contrast = round(float(np.mean([s["contrast"] for s in stats])), 1)
    sharp = round(float(np.mean([s["sharpness"] for s in stats])), 1)
    avg_shot = round(float(np.mean([s["avg_shot_sec"] for s in stats])), 2)
    cpm = round(float(np.mean([s["cuts_per_min"] for s in stats])), 1)
    lufs = round(float(np.mean([s["lufs"] for s in stats])), 1)
    bpms = [s["bpm"] for s in stats if s.get("bpm")]
    bpm = round(float(np.mean(bpms)), 1) if bpms else None

    hard_tot = sum(s["hard_cuts"] for s in stats)
    soft_tot = sum(s["soft_cuts"] for s in stats)
    if hard_tot + soft_tot == 0:
        transition_style = "clean_cut"
    elif soft_tot > hard_tot:
        transition_style = "smooth_dissolve"
    else:
        transition_style = "crisp_hard_cut"

    if avg_shot < 2.2:
        pacing = "fast_reel"
    elif avg_shot <= 4.5:
        pacing = "dynamic"
    else:
        pacing = "calm_documentary"

    lut = _pick_lut(warmth, contrast, sat, bright)
    # Gentle clarity scaled to reference crispness (never over-sharpen already sharp 4K!)
    clarity = 0.10 if sharp >= 350 else (0.14 if sharp >= 180 else 0.18)
    target_lufs = max(-24.0, min(-11.0, lufs))
    fix_exposure = bright < 102

    existing = load_learned_style(slug)
    notes = custom_notes if custom_notes is not None else str(existing.get("custom_notes") or "")
    auto_summary = (
        f"Match client reference: {lut.replace('.cube', '').replace('_', ' ')} look, "
        f"{pacing.replace('_', ' ')} pacing (~{avg_shot}s/shot), "
        f"{transition_style.replace('_', ' ')} transitions, clarity {clarity:.2f}, "
        f"loudness {target_lufs:.0f} LUFS" + (f", music ~{bpm:.0f} BPM" if bpm else "") + "."
    )

    prefs = {
        **(existing.get("preferences") or {}),
        "lut": lut,
        "clarity": clarity,
        "fix_exposure": fix_exposure,
        "pacing": pacing,
        "avg_shot_sec": avg_shot,
        "cuts_per_min": cpm,
        "transition_style": transition_style,
        "target_lufs": target_lufs,
        "bpm": bpm,
        "color_profile": {
            "warmth": warmth,
            "saturation": sat,
            "brightness": bright,
            "contrast": contrast,
            "sharpness": sharp,
        },
        "auto_summary": auto_summary,
    }
    payload = {
        "client": slug,
        "source": "reference_videos",
        "references": [s["file"] for s in stats],
        "reference_details": stats,
        "approved_runs": int(existing.get("approved_runs", 0)) + 1,
        "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "custom_notes": notes,
        "preferences": prefs,
    }
    out_p = learned_style_path(slug)
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"STYLE_LEARNED_OK: {slug} | {auto_summary}")
    return payload


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python src/core/style_learner.py <client_slug>")
        sys.exit(1)
    res = learn_client_style(sys.argv[1])
    print(json.dumps(res["preferences"], indent=2))

#!/usr/bin/env python3
"""
Automated Broadcast & Ad-Safe QA Gate (zero AI tokens, FFmpeg + Python).
Checks any rendered MP4 for:
  - Stream metadata (codec, resolution, FPS, bitrate, duration, audio sample rate)
  - Loudness compliance (EBU R128 LUFS, LRA, True Peak dBFS)
  - Sharpness retention vs. optional --ref raw source (writes BEFORE_AFTER_CLARITY.png!)
  - Unintended frozen-frame glitches (FFmpeg freezedetect)
  - Optional subtitle reading speed (CPS) check if --srt provided
Writes structured QA_REPORT.md + qa_report.json.

Usage:
  python ovs.py qa --video final.mp4 --out-dir qa --ref source.mp4
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from pathlib import Path


def probe_media(video: Path) -> dict:
    r = subprocess.run([
        "ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(video)
    ], capture_output=True, text=True, check=True)
    return json.loads(r.stdout)


def check_loudness(video: Path) -> dict:
    r = subprocess.run([
        "ffmpeg", "-hide_banner", "-i", str(video), "-af", "ebur128=peak=true", "-f", "null", "-"
    ], capture_output=True, text=True)
    txt = r.stderr
    lufs = re.findall(r"\bI:\s*(-?[\d.]+)\s*LUFS", txt)
    lra = re.findall(r"\bLRA:\s*(-?[\d.]+)\s*LU", txt)
    peak = re.findall(r"\bPeak:\s*(-?[\d.]+)\s*dBFS", txt)
    return {
        "integrated_lufs": float(lufs[-1]) if lufs else None,
        "lra_lu": float(lra[-1]) if lra else None,
        "true_peak_dbfs": float(peak[-1]) if peak else None,
    }


def check_freezes(video: Path, min_dur: float = 0.6) -> list[str]:
    r = subprocess.run([
        "ffmpeg", "-hide_banner", "-i", str(video),
        "-vf", f"freezedetect=n=-50dB:d={min_dur:.2f}", "-an", "-f", "null", "-"
    ], capture_output=True, text=True)
    return re.findall(r"lavfi\.freezedetect\.freeze_duration:\s*([\d.]+)", r.stderr)


def check_srt_cps(srt_path: Path | None, max_cps: float = 21.0) -> list[str]:
    if not srt_path or not srt_path.exists():
        return []
    try:
        import pysubs2
        subs = pysubs2.load(str(srt_path))
        warns = []
        for i, ev in enumerate(subs, 1):
            dur = max(0.05, (ev.end - ev.start) / 1000.0)
            cps = len(ev.plaintext.replace("\n", " ")) / dur
            if cps > max_cps:
                warns.append(f"Cue {i}: {cps:.1f} CPS (>{max_cps})")
        return warns
    except Exception:
        return []


def _median_sharpness_and_mid(video: Path, samples: int = 6):
    try:
        import cv2
        import numpy as np
        cap = cv2.VideoCapture(str(video))
        if not cap.isOpened():
            return None, None
        total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
        step = max(1, total // max(1, samples))
        vals = []
        mid_frame = None
        for idx in range(0, total, step):
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ok, frame = cap.read()
            if not ok:
                continue
            vals.append(float(cv2.Laplacian(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()))
            if mid_frame is None and idx >= (total // 2) - step:
                mid_frame = frame
        cap.release()
        return (round(float(np.median(vals)), 1) if vals else None), mid_frame
    except Exception:
        return None, None


def _write_clarity_preview(ref_frame, out_frame, out_png: Path) -> bool:
    try:
        import cv2
        import numpy as np
        h, w = out_frame.shape[:2]
        rf = cv2.resize(ref_frame, (w, h), interpolation=cv2.INTER_CUBIC) if ref_frame.shape[:2] != (h, w) else ref_frame
        ch, cw = max(120, int(h * 0.55)), max(120, int(w * 0.55))
        y0, x0 = (h - ch) // 2, (w - cw) // 2
        ca = cv2.resize(rf[y0 : y0 + ch, x0 : x0 + cw], (540, 540), interpolation=cv2.INTER_CUBIC)
        cb = cv2.resize(out_frame[y0 : y0 + ch, x0 : x0 + cw], (540, 540), interpolation=cv2.INTER_CUBIC)
        for img, txt, col in ((ca, "SOURCE (REF)", (255, 255, 255)), (cb, "OUTPUT", (120, 245, 160))):
            cv2.putText(img, txt, (18, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (0, 0, 0), 5)
            cv2.putText(img, txt, (18, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.85, col, 2)
        cv2.imwrite(str(out_png), np.hstack([ca, cb]))
        return True
    except Exception:
        return False


def run_qa(video: Path, out_dir: Path, target_lufs: float = -14.0, srt: Path | None = None, ref: Path | None = None) -> dict:
    out_dir.mkdir(parents=True, exist_ok=True)
    info = probe_media(video)
    vstream = next((s for s in info.get("streams", []) if s.get("codec_type") == "video"), {})
    astream = next((s for s in info.get("streams", []) if s.get("codec_type") == "audio"), {})
    dur = float(info.get("format", {}).get("duration", 0.0))
    size_mb = round(video.stat().st_size / (1024 * 1024), 2)
    out_br = round(int(vstream.get("bit_rate") or info.get("format", {}).get("bit_rate") or 0) / 1_000_000.0, 2)
    loud = check_loudness(video) if astream else {"integrated_lufs": None, "lra_lu": None, "true_peak_dbfs": None}
    freezes = check_freezes(video)
    cps_warns = check_srt_cps(srt)
    sharp_out, mid_out = _median_sharpness_and_mid(video)
    sharp_ref, mid_ref = _median_sharpness_and_mid(ref) if (ref and ref.exists()) else (None, None)
    sharp_retention = round(100.0 * sharp_out / max(1e-3, sharp_ref), 1) if (sharp_out and sharp_ref) else None

    preview_path = ""
    if mid_ref is not None and mid_out is not None:
        png = out_dir / "BEFORE_AFTER_CLARITY.png"
        if _write_clarity_preview(mid_ref, mid_out, png):
            preview_path = str(png)

    issues: list[str] = []
    if sharp_retention is not None and sharp_retention < 88.0:
        issues.append(f"Sharpness drop detected: {sharp_retention}% of source ({sharp_out} vs {sharp_ref}) — check upscale/CRF/blur filters!")
    if loud["true_peak_dbfs"] is not None and loud["true_peak_dbfs"] > -0.8:
        issues.append(f"Audio true peak hot: {loud['true_peak_dbfs']} dBFS (target <= -1.0 dBFS)")
    if loud["integrated_lufs"] is not None and abs(loud["integrated_lufs"] - target_lufs) > 2.5:
        issues.append(f"Loudness off target: {loud['integrated_lufs']} LUFS (target {target_lufs} LUFS)")
    if freezes:
        issues.append(f"Detected {len(freezes)} frozen segment(s) >= 0.6s: {', '.join(freezes[:5])}s")
    if cps_warns:
        issues.append(f"Caption CPS warnings: {len(cps_warns)}")

    sharp_line = f"`{sharp_out}`"
    if sharp_ref is not None:
        sharp_line = f"`{sharp_out}` vs source `{sharp_ref}` (**{sharp_retention}% retained**)"

    report = {
        "video": str(video),
        "duration_sec": round(dur, 2),
        "size_mb": size_mb,
        "resolution": f"{vstream.get('width', '?')}x{vstream.get('height', '?')}",
        "fps": vstream.get("r_frame_rate", "?"),
        "bitrate_mbps": out_br,
        "video_codec": vstream.get("codec_name", "?"),
        "audio_codec": astream.get("codec_name", "none"),
        "loudness": loud,
        "freezes_sec": [float(x) for x in freezes],
        "sharpness_laplacian": sharp_out,
        "source_sharpness_laplacian": sharp_ref,
        "sharpness_retention_pct": sharp_retention,
        "clarity_preview_png": preview_path,
        "caption_cps_warnings": cps_warns,
        "status": "PASS" if not issues else "WARN",
        "issues": issues,
    }
    (out_dir / "qa_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    md = [
        f"# QA Report — {video.name}",
        f"- **Status:** **{report['status']}**",
        f"- **Specs:** {report['resolution']} · {report['fps']} fps · `{out_br} Mbps` · {report['duration_sec']} s · {report['size_mb']} MB",
        f"- **Codecs:** Video `{report['video_codec']}` / Audio `{report['audio_codec']}`",
        f"- **Sharpness (Laplacian):** {sharp_line}",
        f"- **Loudness:** `{loud['integrated_lufs']} LUFS` · LRA `{loud['lra_lu']} LU` · True Peak `{loud['true_peak_dbfs']} dBFS`",
        f"- **Frozen segments (>=0.6 s):** {len(freezes)}",
    ]
    if preview_path:
        md.append(f"- **Before/After Proof:** `{Path(preview_path).name}`")
    md += ["", "## Issues" if issues else "## Result\nAll automated checks passed cleanly."] + [f"- {i}" for i in issues]
    (out_dir / "QA_REPORT.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"QA_{report['status']}: {out_dir / 'QA_REPORT.md'}")
    if preview_path:
        print(f"CLARITY_PREVIEW: {preview_path}")
    return report


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--target-lufs", type=float, default=-14.0)
    ap.add_argument("--srt", default="")
    ap.add_argument("--ref", default="", help="Optional raw source video to measure sharpness retention pct & save BEFORE_AFTER_CLARITY.png")
    args = ap.parse_args()
    run_qa(Path(args.video), Path(args.out_dir), args.target_lufs, Path(args.srt) if args.srt else None, Path(args.ref) if args.ref else None)


if __name__ == "__main__":
    main()

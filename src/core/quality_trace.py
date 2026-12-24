#!/usr/bin/env python3
"""
Stage-by-Stage Picture Quality & Softness Tracer (zero AI tokens, FFprobe + OpenCV).
Compares raw source -> merged rough cut -> final export to show EXACTLY where
resolution, bitrate, FPS, or sharpness is being lost — and writes an optional
zoomed side-by-side Before | After PNG proof.

Usage:
  python ovs.py trace-quality --raw raw.mp4 --merged merged.mp4 --final final.mp4
  python ovs.py trace-quality --raw raw.mp4 --final final.mp4 --compare softness_check.png
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np


def _probe_stage(label: str, path: Path) -> dict:
    r = subprocess.run([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate,bit_rate,codec_name,pix_fmt",
        "-show_entries", "format=bit_rate,duration,size",
        "-of", "json", str(path),
    ], capture_output=True, text=True, check=True)
    info = json.loads(r.stdout)
    st = info["streams"][0]
    fmt = info.get("format", {})
    w, h = int(st["width"]), int(st["height"])
    num, den = (st.get("r_frame_rate", "30/1") + "/1").split("/")[:2]
    fps = round(float(num) / max(1.0, float(den)), 2)
    br_raw = st.get("bit_rate") or fmt.get("bit_rate") or 0
    mbps = round(int(br_raw) / 1_000_000.0, 2)
    sharp, mid_frame = _sample_sharpness(path)
    return {
        "stage": label,
        "file": str(path),
        "resolution": f"{w}x{h}",
        "width": w,
        "height": h,
        "short_edge": min(w, h),
        "fps": fps,
        "bitrate_mbps": mbps,
        "size_mb": round(int(fmt.get("size") or path.stat().st_size) / (1024 * 1024), 2),
        "codec": st.get("codec_name"),
        "pix_fmt": st.get("pix_fmt"),
        "sharpness_laplacian": sharp,
        "_mid_frame": mid_frame,
    }


def _sample_sharpness(video: Path, samples: int = 8) -> tuple[float, np.ndarray | None]:
    cap = cv2.VideoCapture(str(video))
    if not cap.isOpened():
        return 0.0, None
    total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
    step = max(1, total // max(1, samples))
    vals: list[float] = []
    mid_idx = total // 2
    mid_frame: np.ndarray | None = None
    for idx in range(0, total, step):
        cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
        ok, frame = cap.read()
        if not ok:
            continue
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        vals.append(float(cv2.Laplacian(gray, cv2.CV_64F).var()))
        if mid_frame is None and idx >= mid_idx - step:
            mid_frame = frame
    if mid_frame is None:
        cap.set(cv2.CAP_PROP_POS_FRAMES, min(total - 1, mid_idx))
        ok, f = cap.read()
        if ok:
            mid_frame = f
    cap.release()
    return (round(float(np.median(vals)), 1) if vals else 0.0), mid_frame


def save_side_by_side(raw_frame: np.ndarray, out_frame: np.ndarray, out_png: Path, label_a: str = "RAW SOURCE", label_b: str = "FINAL EXPORT") -> None:
    """Save a crisp zoomed center-crop Before | After PNG for instant eye inspection."""
    h, w = out_frame.shape[:2]
    a_fit = cv2.resize(raw_frame, (w, h), interpolation=cv2.INTER_CUBIC) if raw_frame.shape[:2] != (h, w) else raw_frame
    # Take central 55% crop so edge crispness & micro-detail are unmistakable
    ch, cw = max(120, int(h * 0.55)), max(120, int(w * 0.55))
    y0, x0 = (h - ch) // 2, (w - cw) // 2
    crop_a = cv2.resize(a_fit[y0 : y0 + ch, x0 : x0 + cw], (540, 540), interpolation=cv2.INTER_CUBIC)
    crop_b = cv2.resize(out_frame[y0 : y0 + ch, x0 : x0 + cw], (540, 540), interpolation=cv2.INTER_CUBIC)
    for img, txt, col in ((crop_a, label_a, (255, 255, 255)), (crop_b, label_b, (120, 245, 160))):
        cv2.putText(img, txt, (18, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (0, 0, 0), 5)
        cv2.putText(img, txt, (18, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.85, col, 2)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_png), np.hstack([crop_a, crop_b]))


def trace_quality(
    raw: Path,
    merged: Path | None = None,
    final: Path | None = None,
    out_json: Path | None = None,
    compare_png: Path | None = None,
) -> dict:
    stages: list[dict] = [_probe_stage("raw", raw)]
    if merged and merged.exists():
        stages.append(_probe_stage("merged", merged))
    if final and final.exists():
        stages.append(_probe_stage("final", final))

    findings: list[str] = []
    base = stages[0]
    if base["short_edge"] < 1080 or base["sharpness_laplacian"] < 35.0:
        findings.append(
            f"SOURCE_ALREADY_SOFT: {base['resolution']} @ {base['bitrate_mbps']} Mbps "
            f"(sharpness={base['sharpness_laplacian']}). Ask for original 1080p/4K camera file or restore before zooming."
        )

    for prev, cur in zip(stages, stages[1:]):
        label = f"{prev['stage']} -> {cur['stage']}"
        sharp_ret = round(100.0 * cur["sharpness_laplacian"] / max(1e-3, prev["sharpness_laplacian"]), 1)
        cur["sharpness_retention_vs_prev_pct"] = sharp_ret
        cur["sharpness_retention_vs_raw_pct"] = round(
            100.0 * cur["sharpness_laplacian"] / max(1e-3, base["sharpness_laplacian"]), 1
        )
        if cur["short_edge"] < prev["short_edge"]:
            findings.append(f"RESOLUTION_DROP ({label}): {prev['resolution']} -> {cur['resolution']}")
        elif cur["short_edge"] > prev["short_edge"] and prev["short_edge"] < 1080:
            findings.append(f"UPSCALE_STRETCH ({label}): {prev['resolution']} -> {cur['resolution']} (adds blur/blocks!)")
        if prev["fps"] >= 50 and cur["fps"] <= 30.5:
            findings.append(f"FPS_DROP ({label}): {prev['fps']} fps -> {cur['fps']} fps")
        if prev["bitrate_mbps"] > 0 and cur["bitrate_mbps"] < prev["bitrate_mbps"] * 0.45:
            findings.append(f"BITRATE_DROP ({label}): {prev['bitrate_mbps']} Mbps -> {cur['bitrate_mbps']} Mbps")
        if sharp_ret < 88.0:
            findings.append(
                f"SHARPNESS_DROP ({label}): {sharp_ret}% retained ({prev['sharpness_laplacian']} -> {cur['sharpness_laplacian']})"
            )

    compare_saved = ""
    if compare_png and len(stages) >= 2 and base["_mid_frame"] is not None and stages[-1]["_mid_frame"] is not None:
        save_side_by_side(base["_mid_frame"], stages[-1]["_mid_frame"], compare_png, "RAW SOURCE", f"{stages[-1]['stage'].upper()} EXPORT")
        compare_saved = str(compare_png)

    clean_stages = [{k: v for k, v in s.items() if k != "_mid_frame"} for s in stages]
    verdict = "QUALITY_PRESERVED" if not findings else "SOFTNESS_FOUND"
    report = {
        "verdict": verdict,
        "stages": clean_stages,
        "findings": findings,
        "compare_image": compare_saved,
    }
    if out_json:
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(report, indent=2), encoding="utf-8")

    print(f"TRACE_QUALITY_{verdict}:")
    for s in clean_stages:
        ret = f" | ret={s['sharpness_retention_vs_raw_pct']}%" if "sharpness_retention_vs_raw_pct" in s else ""
        print(
            f"  [{s['stage']:<6}] {s['resolution']} @ {s['fps']}p | {s['bitrate_mbps']} Mbps | "
            f"sharp={s['sharpness_laplacian']}{ret} | {s['codec']}/{s['pix_fmt']} | {s['size_mb']} MB"
        )
    for f in findings:
        print(f"  ! {f}")
    if compare_saved:
        print(f"  Compare PNG: {compare_saved}")
    return report


def main() -> None:
    ap = argparse.ArgumentParser(description="Trace sharpness, resolution, FPS & bitrate across pipeline stages.")
    ap.add_argument("--raw", required=True, help="Original raw clip")
    ap.add_argument("--merged", default="", help="Optional merged rough cut MP4")
    ap.add_argument("--final", default="", help="Optional polished or final export MP4")
    ap.add_argument("--out-json", default="", help="Optional JSON report path")
    ap.add_argument("--compare", default="", help="Optional Before | After PNG output path")
    args = ap.parse_args()
    trace_quality(
        Path(args.raw),
        Path(args.merged) if args.merged else None,
        Path(args.final) if args.final else None,
        Path(args.out_json) if args.out_json else None,
        Path(args.compare) if args.compare else None,
    )


if __name__ == "__main__":
    main()

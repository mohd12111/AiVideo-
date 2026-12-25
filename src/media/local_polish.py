#!/usr/bin/env python3
"""
100% Local Zero-Token Human-Grade Video Finishing Pass (FFmpeg)
Applies:
  - Gentle adjustable Contrast Adaptive Sharpening (--clarity, default 0.14 — crisp, zero halos)
  - Optional fast 3-second Before | After preview PNG (--preview-sec / --compare)
  - RNNoise neural speech denoising (sh.rnnn) — warm & natural, zero robotic gate
  - Shared 3D film LUT (neutral_film_balance.cube) — unifies mixed clips
  - Optional organic film grain (default: 0 for crisp zero-blur output)
  - Optional two-pass vid.stab stabilization
  - Optional frameless editorial .ass subtitle burn-in
  - EBU R128 loudness normalization (-14 LUFS)

Usage:
  python ovs.py polish input.mp4 output.mp4 --clarity 0.14
  python ovs.py polish input.mp4 preview.mp4 --clarity 0.16 --preview-sec 3 --compare before_after.png
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def resolve_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    if os.name == "nt":
        winget_root = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet" / "Packages"
        if winget_root.exists():
            matches = list(winget_root.rglob("ffmpeg.exe"))
            if matches:
                return str(matches[0])
    raise FileNotFoundError("ffmpeg not found on PATH.")


def esc_filter_path(path: Path) -> str:
    return str(path.resolve()).replace("\\", "/").replace(":", "\\:")


def _probe_bitrate_mbps(src: Path) -> float:
    try:
        r = subprocess.run([
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=bit_rate", "-show_entries", "format=bit_rate",
            "-of", "json", str(src),
        ], capture_output=True, text=True, check=True)
        d = json.loads(r.stdout)
        br = d["streams"][0].get("bit_rate") or d.get("format", {}).get("bit_rate") or 0
        return int(br) / 1_000_000.0
    except Exception:
        return 0.0


def _save_compare_png(src: Path, dst: Path, out_png: Path, start_sec: float = 0.0, offset_sec: float = 1.0) -> None:
    import cv2
    import numpy as np

    cap_a = cv2.VideoCapture(str(src))
    cap_b = cv2.VideoCapture(str(dst))
    if not cap_a.isOpened() or not cap_b.isOpened():
        cap_a.release()
        cap_b.release()
        return
    fps_a = cap_a.get(cv2.CAP_PROP_FPS) or 30.0
    fps_b = cap_b.get(cv2.CAP_PROP_FPS) or 30.0
    cap_a.set(cv2.CAP_PROP_POS_FRAMES, int((start_sec + offset_sec) * fps_a))
    cap_b.set(cv2.CAP_PROP_POS_FRAMES, int(offset_sec * fps_b))
    ok_a, fa = cap_a.read()
    ok_b, fb = cap_b.read()
    cap_a.release()
    cap_b.release()
    if not (ok_a and ok_b):
        return
    h, w = fb.shape[:2]
    if fa.shape[:2] != (h, w):
        fa = cv2.resize(fa, (w, h), interpolation=cv2.INTER_CUBIC)
    ch, cw = max(120, int(h * 0.55)), max(120, int(w * 0.55))
    y0, x0 = (h - ch) // 2, (w - cw) // 2
    ca = cv2.resize(fa[y0 : y0 + ch, x0 : x0 + cw], (540, 540), interpolation=cv2.INTER_CUBIC)
    cb = cv2.resize(fb[y0 : y0 + ch, x0 : x0 + cw], (540, 540), interpolation=cv2.INTER_CUBIC)
    for img, txt, col in ((ca, "BEFORE POLISH", (255, 255, 255)), (cb, "AFTER CLARITY", (120, 245, 160))):
        cv2.putText(img, txt, (18, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.85, (0, 0, 0), 5)
        cv2.putText(img, txt, (18, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.85, col, 2)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_png), np.hstack([ca, cb]))
    print(f"Compare PNG saved: {out_png}")


def _auto_exposure_filter(src: Path) -> tuple[str, str]:
    """Auto-detect dark/underexposed, overbright, or flat footage and apply restrained gentle correction ONLY when needed."""
    try:
        import cv2
        import numpy as np
        cap = cv2.VideoCapture(str(src))
        if not cap.isOpened():
            return "", "skipped"
        total = max(1, int(cap.get(cv2.CAP_PROP_FRAME_COUNT)))
        lumas, stds = [], []
        for frac in (0.2, 0.5, 0.8):
            cap.set(cv2.CAP_PROP_POS_FRAMES, min(total - 1, int(total * frac)))
            ok, f = cap.read()
            if ok and f is not None:
                g = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
                lumas.append(float(g.mean()))
                stds.append(float(g.std()))
        cap.release()
        if not lumas:
            return "", "skipped"
        m = float(np.mean(lumas))
        s = float(np.mean(stds))
        if m < 78:
            # Gentle shadow lift + mild contrast
            gamma = min(1.38, 1.0 + (95.0 - m) / 140.0)
            return f"eq=gamma={gamma:.2f}:contrast=1.05:saturation=1.03", f"shadow_lift(luma={m:.0f},gamma={gamma:.2f})"
        if m > 188:
            return "eq=brightness=-0.06:contrast=1.04:gamma=0.92", f"highlight_tame(luma={m:.0f})"
        if s < 34:
            return "eq=contrast=1.08:saturation=1.04", f"flat_contrast_lift(std={s:.0f})"
        return "", f"balanced(luma={m:.0f},std={s:.0f})"
    except Exception:
        return "", "skipped"


def main() -> int:
    parser = argparse.ArgumentParser(description="Zero-token human-grade FFmpeg finishing pass.")
    parser.add_argument("input", help="Input video file")
    parser.add_argument("output", help="Output video file")
    parser.add_argument("--ass", help="Optional .ass subtitle file for frameless burn-in")
    parser.add_argument("--lut", help="Optional custom .cube LUT (defaults to assets/luts/neutral_film_balance.cube)")
    parser.add_argument("--stabilize", action="store_true", help="Run two-pass vid.stab stabilization")
    parser.add_argument("--fix-exposure", action="store_true", help="Auto-detect dark/flat/overbright footage and lift gently")
    parser.add_argument("--no-rnnoise", action="store_true", help="Use mild afftdn instead of RNNoise")
    parser.add_argument("--clarity", type=float, default=0.14, help="Gentle CAS clarity strength 0.0..0.6 (default: 0.14)")
    parser.add_argument("--grain", type=int, default=0, help="Optional subtle film grain 0..6 (default: 0 for crisp output)")
    parser.add_argument("--preview-sec", type=float, default=0.0, help="Render only N seconds for a fast clarity check")
    parser.add_argument("--preview-start", type=float, default=0.0, help="Start timestamp (sec) for --preview-sec")
    parser.add_argument("--compare", default="", help="Optional side-by-side Before | After PNG path")
    args = parser.parse_args()

    ffmpeg = resolve_ffmpeg()
    src = Path(args.input).resolve()
    dst = Path(args.output).resolve()
    dst.parent.mkdir(parents=True, exist_ok=True)

    lut_path = Path(args.lut).resolve() if args.lut else (ROOT / "assets" / "luts" / "neutral_film_balance.cube")
    rnn_path = ROOT / "assets" / "models" / "sh.rnnn"

    clarity = max(0.0, min(0.6, args.clarity))
    src_mbps = _probe_bitrate_mbps(src)
    if src_mbps > 0 and src_mbps < 1.5 and clarity > 0.20:
        print(f"WARN: Low-bitrate source ({src_mbps:.2f} Mbps) — clamping clarity {clarity:.2f} -> 0.16 to avoid amplifying blocks.")
        clarity = 0.16

    vf_parts: list[str] = []
    trf_path: Path | None = None
    if args.stabilize and args.preview_sec <= 0:
        trf_path = dst.parent / f".{dst.stem}.trf"
        print("Pass 1/2: analyzing camera shake (vid.stab)...")
        subprocess.run(
            [ffmpeg, "-y", "-hide_banner", "-i", str(src), "-vf", f"vidstabdetect=shakiness=5:accuracy=12:result='{esc_filter_path(trf_path)}'", "-f", "null", "-"],
            check=True,
        )
        vf_parts.append(f"vidstabtransform=input='{esc_filter_path(trf_path)}':smoothing=14:optzoom=1")

    if args.fix_exposure:
        exp_flt, exp_note = _auto_exposure_filter(src)
        print(f"Auto-exposure check: {exp_note}")
        if exp_flt:
            vf_parts.append(exp_flt)
    if lut_path.exists():
        vf_parts.append(f"lut3d=file='{esc_filter_path(lut_path)}':interp=tetrahedral")
    if clarity > 0.0:
        vf_parts.append(f"cas=strength={clarity:.2f}")
    if args.grain > 0:
        vf_parts.append(f"noise=alls={min(6, args.grain)}:allf=t+u")
    if args.ass and Path(args.ass).exists():
        vf_parts.append(f"ass=filename='{esc_filter_path(Path(args.ass))}'")
    vf_parts.append("format=yuv420p")

    af_parts = ["aresample=48000", "highpass=f=70"]
    if not args.no_rnnoise and rnn_path.exists():
        af_parts.append(f"arnndn=m='{esc_filter_path(rnn_path)}'")
    else:
        af_parts.append("afftdn=nf=-28")
    af_parts.append("loudnorm=I=-14:TP=-1.5:LRA=11")

    cmd = [ffmpeg, "-y", "-hide_banner"]
    if args.preview_sec > 0:
        cmd += ["-ss", f"{max(0.0, args.preview_start):.2f}", "-t", f"{args.preview_sec:.2f}"]
    cmd += [
        "-i", str(src),
        "-vf", ",".join(vf_parts),
        "-af", ",".join(af_parts),
        "-c:v", "libx264", "-profile:v", "high", "-preset", "slow", "-crf", "14",
        "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-movflags", "+faststart",
        str(dst),
    ]
    print(f"Rendering polished video (clarity={clarity:.2f}, grain={args.grain}) -> {dst.name}...")
    subprocess.run(cmd, check=True)
    if trf_path and trf_path.exists():
        trf_path.unlink(missing_ok=True)
    if args.compare:
        _save_compare_png(src, dst, Path(args.compare), start_sec=args.preview_start, offset_sec=min(1.0, args.preview_sec * 0.4) if args.preview_sec > 0 else 1.0)
    print(f"Done: {dst}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

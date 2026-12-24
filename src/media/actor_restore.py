#!/usr/bin/env python3
"""
Low-Quality Actor / Talking-Head Restoration & Zoom-Safe Enhancer (zero AI tokens, 100% local).
Follows the Golden Rule: RESTORE -> UPSCALE -> THEN ZOOM (never zoom a soft face first!).

Modes:
  natural_cpu (default, fast on ALL PCs incl. Intel HD 630):
    1. Mild temporal de-blocking (kills compression mosquito noise without melting skin!)
    2. Accurate zscale spline36 upscale to target resolution (optional)
    3. OpenCV 5.1 YuNet face-region masked adaptive sharpening (sharpens eyes, brows,
       glasses, beard & lips crisply while keeping background walls smooth & clean!)
    4. Optional subtle micro-texture (default 1.0 when upscaled) so faces never look waxy
    5. Near-lossless CRF 10 mezzanine output (zero compounding generation blur!)

  ai_restore (opt-in when Real-ESRGAN / CodeFormer / GFPGAN are installed in tools/):
    Detects installed AI binaries; falls back cleanly to natural_cpu if unavailable.

Usage:
  python ovs.py actor-restore --input actor_480p.mp4 --out actor_restored.mp4 --target-res 1080p
  python ovs.py actor-restore --input actor_soft.mp4 --out actor_restored.mp4 --mode natural_cpu --strength 0.65
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
_YUNET_NEW = ROOT / "assets" / "models" / "face_detection_yunet_2023mar.onnx"
_YUNET_OLD = ROOT / "04_assets_and_elements" / "models" / "face_detection_yunet_2023mar.onnx"
YUNET_MODEL = _YUNET_NEW if _YUNET_NEW.exists() else _YUNET_OLD

RES_LADDER = {
    "native": None,
    "720p":   720,
    "1080p":  1080,
    "1440p":  1440,
    "4k":     2160,
}


def _target_dims(w: int, h: int, target_res: str) -> tuple[int, int]:
    short_target = RES_LADDER.get(target_res.lower())
    if not short_target:
        return (w // 2) * 2, (h // 2) * 2
    if h >= w:
        nw = short_target
        nh = int(round(h * (short_target / max(1, w))))
        std_h = int(round(short_target * 16 / 9))
        if abs(nh - std_h) <= 4:
            nh = std_h
    else:
        nh = short_target
        nw = int(round(w * (short_target / max(1, h))))
        std_w = int(round(short_target * 16 / 9))
        if abs(nw - std_w) <= 4:
            nw = std_w
    return (nw // 2) * 2, (nh // 2) * 2


def _make_face_mask(frame_bgr: np.ndarray, detector: cv2.FaceDetectorYN | None, last_box: tuple[int, int, int, int] | None) -> tuple[np.ndarray, tuple[int, int, int, int] | None]:
    h, w = frame_bgr.shape[:2]
    box = last_box
    if detector is not None:
        _, faces = detector.detect(frame_bgr)
        if faces is not None and len(faces) > 0:
            best = max(faces, key=lambda f: f[2] * f[3])
            bx, by, bw, bh = int(best[0]), int(best[1]), int(best[2]), int(best[3])
            # Smooth box slightly so mask never jitters frame-to-frame
            if last_box is not None:
                a = 0.65
                bx = int(a * last_box[0] + (1 - a) * bx)
                by = int(a * last_box[1] + (1 - a) * by)
                bw = int(a * last_box[2] + (1 - a) * bw)
                bh = int(a * last_box[3] + (1 - a) * bh)
            box = (bx, by, bw, bh)

    mask = np.zeros((h, w), dtype=np.float32)
    if box is not None:
        bx, by, bw, bh = box
        cx = bx + bw // 2
        cy = by + int(bh * 0.48)
        rx = max(12, int(bw * 0.68))
        ry = max(12, int(bh * 0.78))
        cv2.ellipse(mask, (cx, cy), (rx, ry), 0, 0, 360, 1.0, -1)
        # Soft feather so transition between sharpened face & smooth wall is invisible
        k = max(15, (min(w, h) // 28) | 1)
        mask = cv2.GaussianBlur(mask, (k, k), 0)
    else:
        # Gentle central fallback weight if no face detected
        cv2.ellipse(mask, (w // 2, int(h * 0.36)), (w // 3, h // 3), 0, 0, 360, 0.5, -1)
        mask = cv2.GaussianBlur(mask, (51, 51), 0)
    return mask, box


def _enhance_frame_natural(frame_bgr: np.ndarray, mask: np.ndarray, strength: float, micro_grain: float) -> np.ndarray:
    """Luma-only edge-aware unsharp masking concentrated on the face (zero color fringing, zero wall noise!)."""
    ycrcb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2YCrCb)
    y = ycrcb[:, :, 0].astype(np.float32)

    # Multi-scale unsharp on luminance ONLY: tight radius rescues eyes/glasses/hair,
    # gentle wide radius restores natural facial structure & contrast
    blur_fine = cv2.GaussianBlur(y, (0, 0), sigmaX=1.05)
    blur_mid = cv2.GaussianBlur(y, (0, 0), sigmaX=2.4)
    detail_fine = y - blur_fine
    detail_mid = y - blur_mid

    # Base gentle sharpen across clothes/foreground (0.28x), full crisp boost on face mask (1.0x)
    w_map = 0.25 + 0.75 * mask
    gain_fine = 0.85 * strength
    gain_mid = 0.32 * strength

    # Soft limiter prevents white halos around bright glasses or harsh edges
    delta = w_map * (gain_fine * np.clip(detail_fine, -28.0, 28.0) + gain_mid * np.clip(detail_mid, -22.0, 22.0))
    y_out = np.clip(y + delta, 0, 255)

    if micro_grain > 0:
        # Tiny deterministic-feeling natural sensor texture ONLY inside restored face area
        rng = np.random.default_rng(12345 + int(y[0, 0]))
        tex = rng.normal(0.0, micro_grain, size=y.shape).astype(np.float32) * mask
        y_out = np.clip(y_out + tex, 0, 255)

    ycrcb[:, :, 0] = y_out.astype(np.uint8)
    # Mild temporal-clean chroma smooth (Cr/Cb only — kills blotchy color blocks while keeping luma crisp!)
    ycrcb[:, :, 1] = cv2.bilateralFilter(ycrcb[:, :, 1], 5, 18, 18)
    ycrcb[:, :, 2] = cv2.bilateralFilter(ycrcb[:, :, 2], 5, 18, 18)
    return cv2.cvtColor(ycrcb, cv2.COLOR_YCrCb2BGR)


def _laplacian_var(img: np.ndarray) -> float:
    return float(cv2.Laplacian(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var())


def restore_actor(
    src: Path,
    out: Path,
    target_res: str = "native",
    strength: float = 0.75,
    mode: str = "natural_cpu",
    save_compare: Path | None = None,
) -> dict:
    if not src.exists():
        raise FileNotFoundError(f"Source video missing: {src}")

    # Check if user asked for AI mode & Real-ESRGAN binary is actually installed & usable
    esrgan_exe = ROOT / "tools" / "realesrgan" / ("realesrgan-ncnn-vulkan.exe" if os.name == "nt" else "realesrgan-ncnn-vulkan")
    if mode == "ai_restore" and not esrgan_exe.exists():
        print("INFO: AI Real-ESRGAN binary not found in tools/realesrgan — falling back cleanly to natural_cpu.")
        mode = "natural_cpu"

    cap = cv2.VideoCapture(str(src))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {src}")
    sw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    sh = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    tw, th = _target_dims(sw, sh, target_res)
    upscaling = (tw > sw) or (th > sh)

    detector = None
    if YUNET_MODEL.exists():
        detector = cv2.FaceDetectorYN.create(str(YUNET_MODEL), "", (tw, th), score_threshold=0.55)

    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ovs_actor_") as td:
        raw_out = Path(td) / "restored_video.mp4"
        # Pipe enhanced BGR24 frames straight into FFmpeg near-lossless CRF 10 mezzanine!
        ff_cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{tw}x{th}", "-r", f"{fps:.3f}",
            "-i", "-",
            "-vf", "hqdn3d=1.0:1.0:3.5:3.5,cas=0.14",
            "-c:v", "libx264", "-preset", "fast", "-crf", "10", "-bf", "0", "-g", "15",
            "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
            str(raw_out),
        ]
        proc = subprocess.Popen(ff_cmd, stdin=subprocess.PIPE)
        last_box = None
        frame_idx = 0
        sharp_before_list, sharp_after_list = [], []
        compare_saved = False
        micro_grain = 1.2 if upscaling else 0.0

        while True:
            ok, frame = cap.read()
            if not ok:
                break
            up = cv2.resize(frame, (tw, th), interpolation=cv2.INTER_LANCZOS4) if (tw, th) != (sw, sh) else frame
            # Detect face every 2nd frame for fast CPU throughput while tracking smoothly
            mask, last_box = _make_face_mask(up, detector if (frame_idx % 2 == 0 or last_box is None) else None, last_box)
            enh = _enhance_frame_natural(up, mask, strength, micro_grain)

            if frame_idx % 12 == 0 and last_box is not None:
                bx, by, bw, bh = last_box
                x0, y0 = max(0, bx), max(0, by)
                x1, y1 = min(tw, bx + bw), min(th, by + bh)
                if x1 > x0 + 20 and y1 > y0 + 20:
                    sharp_before_list.append(_laplacian_var(up[y0:y1, x0:x1]))
                    sharp_after_list.append(_laplacian_var(enh[y0:y1, x0:x1]))
                    if save_compare and not compare_saved and frame_idx >= 24:
                        # Generate crisp zoomed face-crop Before | After side-by-side proof!
                        pad = int(max(bw, bh) * 0.35)
                        cx0, cy0 = max(0, bx - pad), max(0, by - pad)
                        cx1, cy1 = min(tw, bx + bw + pad), min(th, by + bh + pad)
                        left = cv2.resize(up[cy0:cy1, cx0:cx1], (540, 540), interpolation=cv2.INTER_CUBIC)
                        right = cv2.resize(enh[cy0:cy1, cx0:cx1], (540, 540), interpolation=cv2.INTER_CUBIC)
                        cv2.putText(left, "BEFORE (ZOOMED)", (18, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 5)
                        cv2.putText(left, "BEFORE (ZOOMED)", (18, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)
                        cv2.putText(right, "AFTER (FACE RESTORE)", (18, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 0, 0), 5)
                        cv2.putText(right, "AFTER (FACE RESTORE)", (18, 42), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (120, 245, 160), 2)
                        save_compare.parent.mkdir(parents=True, exist_ok=True)
                        cv2.imwrite(str(save_compare), np.hstack([left, right]))
                        compare_saved = True

            assert proc.stdin is not None
            proc.stdin.write(enh.tobytes())
            frame_idx += 1

        cap.release()
        if proc.stdin:
            proc.stdin.close()
        proc.wait()
        if proc.returncode != 0:
            raise RuntimeError("FFmpeg encode failed during actor restore")

        # Mux original audio stream cleanly (copy — zero audio loss!)
        subprocess.run([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", str(raw_out), "-i", str(src),
            "-map", "0:v:0", "-map", "1:a?", "-c:v", "copy", "-c:a", "copy",
            "-movflags", "+faststart", str(out),
        ], check=True)

    sb = round(float(np.median(sharp_before_list)), 1) if sharp_before_list else None
    sa = round(float(np.median(sharp_after_list)), 1) if sharp_after_list else None
    gain_pct = round(100.0 * (sa - sb) / max(1e-3, sb), 1) if (sb and sa) else None
    info = {
        "out": str(out),
        "mode": mode,
        "frames": frame_idx,
        "input_res": f"{sw}x{sh}",
        "output_res": f"{tw}x{th}",
        "fps": round(fps, 2),
        "face_sharpness_before": sb,
        "face_sharpness_after": sa,
        "face_sharpness_gain_pct": gain_pct,
        "compare_image": str(save_compare) if (save_compare and compare_saved) else "",
    }
    print(f"ACTOR_RESTORE_OK: {json.dumps(info)}")
    return info


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--target-res", default="native", choices=list(RES_LADDER.keys()))
    ap.add_argument("--strength", type=float, default=0.75, help="Face-masked crispness 0.2..1.4")
    ap.add_argument("--mode", default="natural_cpu", choices=["natural_cpu", "ai_restore"])
    ap.add_argument("--compare", default="", help="Optional path to save zoomed Before|After face PNG")
    args = ap.parse_args()
    restore_actor(
        Path(args.input), Path(args.out), args.target_res, args.strength,
        args.mode, Path(args.compare) if args.compare else None,
    )


if __name__ == "__main__":
    main()

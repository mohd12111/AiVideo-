#!/usr/bin/env python3
"""
Universal Studio Mastering Exporter (zero AI tokens, device-aware).
Exports 720p / 1080p / 1440p (2K) / 2160p (4K) / 4320p (8K) at 24p / 30p / 60p / 120p
with auto-detected hardware acceleration (NVIDIA NVENC, Intel QSV, AMD AMF, Apple VideoToolbox)
or reliable CPU mastering codecs (libx264, libx265 10-bit, libsvtav1, ProRes 422 HQ, DNxHR).

Usage:
  python ovs.py export-master --input in.mp4 --out out.mp4 --res 4k --fps 60 --profile master_hevc10
  python ovs.py export-master --input in.mp4 --out out.mp4 --res 1080p --fps 60 --profile auto --denoise --deband
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

RES_LADDER = {
    "720p":  (1280, 720),
    "1080p": (1920, 1080),
    "1440p": (2560, 1440),
    "2k":    (2560, 1440),
    "4k":    (3840, 2160),
    "2160p": (3840, 2160),
    "8k":    (7680, 4320),
    "4320p": (7680, 4320),
}

BITRATE_MBPS = {
    # (30p_mbps, 60p_mbps) — high-quality studio floors
    "720p":  (8, 12),
    "1080p": (18, 26),
    "1440p": (32, 48),
    "2k":    (32, 48),
    "4k":    (55, 82),
    "2160p": (55, 82),
    "8k":    (130, 190),
    "4320p": (130, 190),
}


def _probe_video(path: Path) -> tuple[int, int, float]:
    r = subprocess.run([
        "ffprobe", "-v", "error", "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate", "-of", "json", str(path)
    ], capture_output=True, text=True, check=True)
    st = json.loads(r.stdout)["streams"][0]
    w, h = int(st["width"]), int(st["height"])
    num, den = (st.get("r_frame_rate", "30/1") + "/1").split("/")[:2]
    fps = float(num) / max(1.0, float(den))
    return w, h, fps


def _encoder_works(enc: str) -> bool:
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x180:rate=30:duration=0.2", "-c:v", enc, "-f", "null", "-"]
    try:
        return subprocess.run(cmd, capture_output=True, timeout=10).returncode == 0
    except Exception:
        return False


def _pick_auto_encoder() -> tuple[str, list[str], str]:
    # Probe GPU encoders in priority order — only pick one that ACTUALLY passes on this device!
    for enc, args in [
        ("h264_nvenc",        ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "19", "-pix_fmt", "yuv420p"]),
        ("h264_videotoolbox", ["-c:v", "h264_videotoolbox", "-q:v", "65", "-pix_fmt", "yuv420p"]),
        ("h264_qsv",          ["-c:v", "h264_qsv", "-global_quality", "19", "-pix_fmt", "nv12"]),
        ("h264_amf",          ["-c:v", "h264_amf", "-quality", "quality", "-pix_fmt", "yuv420p"]),
    ]:
        if _encoder_works(enc):
            return enc, args, ".mp4"
    return "libx264", ["-c:v", "libx264", "-profile:v", "high", "-preset", "slow", "-crf", "14", "-pix_fmt", "yuv420p"], ".mp4"


def _encoder_args(profile: str, res_key: str, fps: int) -> tuple[str, list[str], str]:
    b30, b60 = BITRATE_MBPS.get(res_key, (18, 26))
    tgt_mbps = b60 if fps >= 50 else b30

    if profile == "auto":
        return _pick_auto_encoder()
    if profile == "draft_qsv":
        if _encoder_works("h264_qsv"):
            return "h264_qsv", ["-c:v", "h264_qsv", "-b:v", f"{tgt_mbps}M", "-pix_fmt", "nv12"], ".mp4"
        return "libx264", ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p"], ".mp4"
    if profile == "social_h264":
        return "libx264", ["-c:v", "libx264", "-profile:v", "high", "-preset", "slow", "-crf", "14", "-pix_fmt", "yuv420p"], ".mp4"
    if profile == "master_hevc10":
        if _encoder_works("hevc_nvenc"):
            return "hevc_nvenc", ["-c:v", "hevc_nvenc", "-preset", "p6", "-cq", "17", "-pix_fmt", "p010le"], ".mp4"
        return "libx265", ["-c:v", "libx265", "-preset", "medium", "-crf", "15", "-pix_fmt", "yuv420p10le", "-tag:v", "hvc1"], ".mp4"
    if profile == "av1_compact":
        if _encoder_works("av1_nvenc"):
            return "av1_nvenc", ["-c:v", "av1_nvenc", "-preset", "p5", "-cq", "20", "-pix_fmt", "p010le"], ".mp4"
        return "libsvtav1", ["-c:v", "libsvtav1", "-preset", "5", "-crf", "20", "-pix_fmt", "yuv420p10le"], ".mp4"
    if profile == "cinema_prores":
        return "prores_ks", ["-c:v", "prores_ks", "-profile:v", "3", "-pix_fmt", "yuv422p10le"], ".mov"
    if profile == "broadcast_dnxhr":
        return "dnxhd", ["-c:v", "dnxhd", "-profile:v", "dnxhr_hqx", "-pix_fmt", "yuv422p10le"], ".mov"
    raise ValueError(f"Unknown profile: {profile}")


def export_master(
    src: Path,
    out: Path,
    res: str = "1080p",
    fps: int = 30,
    profile: str = "social_h264",
    interp_mode: str = "fast",
    denoise: bool = False,
    deband: bool = False,
    sharpen: float = 0.18,
) -> dict:
    sw, sh, sfps = _probe_video(src)
    res_key = res.lower()
    if res_key not in RES_LADDER:
        raise ValueError(f"Unknown resolution '{res}'. Choices: {', '.join(RES_LADDER)}")

    lw, lh = RES_LADDER[res_key]
    # Preserve portrait vs landscape automatically!
    tw, th = (lh, lw) if sh > sw else (lw, lh)
    if sw == sh:
        tw = th = min(lw, lh)

    vf: list[str] = []
    if denoise:
        vf.append("hqdn3d=1.5:1.5:6:6")

    # Prefer zscale (10-bit accurate spline36) when available, else lanczos
    if (tw, th) != (sw, sh):
        vf.append(f"zscale=w={tw}:h={th}:filter=spline36:dither=error_diffusion")

    if abs(fps - sfps) > 0.5:
        if interp_mode == "optical_flow":
            vf.append(f"minterpolate=fps={fps}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1")
        else:
            vf.append(f"framerate=fps={fps}:interp_start=0:interp_end=255:scene=100")
    else:
        vf.append(f"fps={fps}")

    if deband:
        vf.append("deband=1thr=0.02:2thr=0.02:3thr=0.02:blur=1")
    if sharpen > 0:
        vf.append(f"cas={max(0.0, min(1.0, sharpen)):.2f}")

    enc_name, enc_args, suggested_ext = _encoder_args(profile, res_key, fps)
    if out.suffix.lower() != suggested_ext and suggested_ext == ".mov":
        out = out.with_suffix(".mov")
    out.parent.mkdir(parents=True, exist_ok=True)

    audio_args = ["-c:a", "pcm_s16le", "-ar", "48000"] if suggested_ext == ".mov" else ["-c:a", "aac", "-b:a", "256k", "-ar", "48000"]
    color_tags = ["-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709"]
    mov_flags = [] if suggested_ext == ".mov" else ["-movflags", "+faststart"]

    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(src), "-vf", ",".join(vf),
        *enc_args, *color_tags, *audio_args, *mov_flags, str(out),
    ]
    subprocess.run(cmd, check=True)
    info = {
        "out": str(out), "encoder": enc_name, "profile": profile,
        "resolution": f"{tw}x{th}", "fps": fps, "size_bytes": out.stat().st_size,
    }
    print(f"MASTER_EXPORT_OK: {json.dumps(info)}")
    return info


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--res", default="1080p", choices=list(RES_LADDER.keys()))
    ap.add_argument("--fps", type=int, default=30, choices=[24, 25, 30, 50, 60, 120])
    ap.add_argument("--profile", default="auto", choices=["auto", "draft_qsv", "social_h264", "master_hevc10", "av1_compact", "cinema_prores", "broadcast_dnxhr"])
    ap.add_argument("--interp-mode", default="fast", choices=["fast", "optical_flow"])
    ap.add_argument("--denoise", action="store_true")
    ap.add_argument("--deband", action="store_true", help="Opt-in debanding only if dark gradients band (OFF by default for max crispness)")
    ap.add_argument("--sharpen", type=float, default=0.18)
    args = ap.parse_args()
    export_master(
        Path(args.input), Path(args.out), args.res, args.fps, args.profile,
        args.interp_mode, args.denoise, args.deband, args.sharpen,
    )


if __name__ == "__main__":
    main()

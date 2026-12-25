#!/usr/bin/env python3
"""
4K Camera Motion & Beat-Synced Animation FX (zero AI tokens, 100% local, FFmpeg native).
Applies smooth cinema moves at native / 4K resolution with CRF 10 mezzanine output:
  slow_push | slow_pull | pan_lr | pan_rl | beat_punch | micro_drift | ken_burns_4k | mask_reveal

Auto-clamps zoom ceiling safely so soft footage never turns blurry!

Usage:
  python ovs.py animate --input clip.mp4 --out moved.mp4 --fx slow_push
  python ovs.py animate --input photo.jpg --out hero_4k.mp4 --fx ken_burns_4k --duration 4.0
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

FX_LIST = ["slow_push", "slow_pull", "pan_lr", "pan_rl", "beat_punch", "micro_drift", "ken_burns_4k", "mask_reveal"]
IMG_EXTS = {".jpg", ".jpeg", ".png", ".webp"}


def _probe(p: Path) -> dict:
    r = subprocess.run([
        "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(p)
    ], capture_output=True, text=True, check=True)
    d = json.loads(r.stdout)
    vs = next(s for s in d["streams"] if s["codec_type"] == "video")
    aus = next((s for s in d["streams"] if s["codec_type"] == "audio"), None)
    num, den = (vs.get("r_frame_rate", "30/1") + "/1").split("/")[:2]
    return {
        "w": int(vs["width"]),
        "h": int(vs["height"]),
        "fps": round(float(num) / max(1.0, float(den)), 2),
        "dur": float(d.get("format", {}).get("duration") or 0.0),
        "has_audio": aus is not None,
    }


def apply_motion(
    src: Path,
    out: Path,
    fx: str = "slow_push",
    duration: float = 4.0,
    max_zoom: float = 1.08,
    beats_json: Path | None = None,
) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    is_img = src.suffix.lower() in IMG_EXTS
    info = _probe(src)
    w, h = (info["w"] // 2) * 2, (info["h"] // 2) * 2
    if is_img:
        fps = 30.0
        dur = max(1.0, duration)
        if min(w, h) < 2160 and fx == "ken_burns_4k":
            if h >= w:
                w, h = 2160, 3840
            else:
                w, h = 3840, 2160
    else:
        fps = info["fps"] if info["fps"] > 0 else 30.0
        dur = max(0.5, info["dur"])
        # Clamp zoom safely based on source resolution so soft clips don't turn mushy!
        safe_cap = 1.12 if min(w, h) >= 2160 else (1.08 if min(w, h) >= 1080 else 1.02)
        max_zoom = min(max_zoom, safe_cap)

    n_frames = max(15, int(round(dur * fps)))
    step = (max_zoom - 1.0) / max(1, n_frames)

    if fx == "slow_push" or fx == "ken_burns_4k":
        vf = f"scale={w*2}:{h*2}:force_original_aspect_ratio=increase,crop={w*2}:{h*2},zoompan=z='min(zoom+{step:.6f},{max_zoom:.3f})':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={fps:.2f}"
        if is_img:
            vf = f"scale={w*2}:{h*2}:force_original_aspect_ratio=increase,crop={w*2}:{h*2},zoompan=z='min(zoom+{step:.6f},{max_zoom:.3f})':d={n_frames}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={fps:.2f}"
    elif fx == "slow_pull":
        vf = f"scale={w*2}:{h*2}:force_original_aspect_ratio=increase,crop={w*2}:{h*2},zoompan=z='max({max_zoom:.3f}-on*{step:.6f},1.0)':d={n_frames if is_img else 1}:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={fps:.2f}"
    elif fx == "pan_lr":
        vf = f"scale={int(w*1.12)}:{int(h*1.12)}:force_original_aspect_ratio=increase,crop={w}:{h}:x='(iw-{w})*min(1,t/{dur:.3f})':y='(ih-{h})/2'"
    elif fx == "pan_rl":
        vf = f"scale={int(w*1.12)}:{int(h*1.12)}:force_original_aspect_ratio=increase,crop={w}:{h}:x='(iw-{w})*(1-min(1,t/{dur:.3f}))':y='(ih-{h})/2'"
    elif fx == "micro_drift":
        vf = f"scale={int(w*1.04)}:{int(h*1.04)}:flags=lanczos,crop={w}:{h}:x='(iw-{w})/2+sin(t*0.8)*{(w*0.008):.1f}':y='(ih-{h})/2+cos(t*0.6)*{(h*0.008):.1f}'"
    elif fx == "beat_punch":
        beats = []
        if beats_json and beats_json.exists():
            beats = json.loads(beats_json.read_text(encoding="utf-8")).get("beats", [])[:12]
        if beats:
            expr = "+".join(f"between(t,{b:.2f},{b+0.20:.2f})" for b in beats)
            z = f"1+{(max_zoom-1.0):.3f}*min(1,{expr})"
        else:
            z = f"1+{(max_zoom-1.0):.3f}*max(0,sin(t*3.14159))"
        vf = f"scale={w*2}:{h*2}:flags=lanczos,zoompan=z='{z}':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={w}x{h}:fps={fps:.2f}"
    elif fx == "mask_reveal":
        vf = f"scale={w}:{h}:flags=lanczos,fade=t=in:st=0:d=0.55"
    else:
        vf = f"scale={w}:{h}:flags=lanczos"

    in_args = (["-loop", "1", "-t", f"{dur:.2f}", "-i", str(src)] if is_img else ["-i", str(src)])
    a_args = (["-c:a", "copy"] if (not is_img and info["has_audio"]) else ["-an"])
    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        *in_args, "-vf", f"{vf},format=yuv420p",
        "-c:v", "libx264", "-preset", "fast", "-crf", "10", "-bf", "0", "-g", "15",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        *a_args, "-t", f"{dur:.2f}", "-movflags", "+faststart", str(out),
    ], check=True)
    print(f"ANIMATE_OK ({fx}, {w}x{h}@{fps:.2f}p, max_zoom={max_zoom:.2f}): {out}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Apply smooth 4K camera moves & beat-synced punches.")
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--fx", default="slow_push", choices=FX_LIST)
    ap.add_argument("--duration", type=float, default=4.0, help="Duration for still images (sec)")
    ap.add_argument("--max-zoom", type=float, default=1.08)
    ap.add_argument("--beats", default="", help="Optional beats.json from librosa")
    args = ap.parse_args()
    apply_motion(Path(args.input), Path(args.out), args.fx, args.duration, args.max_zoom, Path(args.beats) if args.beats else None)


if __name__ == "__main__":
    main()

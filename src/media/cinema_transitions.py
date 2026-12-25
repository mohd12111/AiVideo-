#!/usr/bin/env python3
"""
4K/60p Audio-Preserving Cinema Transitions Joiner v2 (zero AI tokens, FFmpeg native).
Upgrades:
  - Preserves TRUE source resolution (incl. 4K) & source FPS (24/30/60p — never forces 30p!)
  - Near-lossless CRF 10 mezzanine encode (zero compounding blur!)
  - Stereo `acrossfade` keeps dialogue & room tone intact (never drops audio!)
  - 18 curated cinema transitions + batch `--sequence` mode
  - Optional subtle -22 dB real foley SFX coupling when matching files exist in assets/audio/sfx/

Usage:
  python ovs.py transition --a clip1.mp4 --b clip2.mp4 --type whip_left --duration 0.40 --out joined.mp4
  python ovs.py transition --sequence a.mp4,b.mp4,c.mp4 --type dissolve --out timeline.mp4
"""
from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

XFADE_MAP: dict[str, str] = {
    # Motion / Whip
    "whip_left":      "smoothleft",
    "whip_right":     "smoothright",
    "whip_up":        "smoothup",
    "whip_down":      "smoothdown",
    # Optical / Light
    "dissolve":       "fade",
    "luma_fade":      "fadeblack",
    "film_burn":      "fadewhite",
    "exposure_dip":   "fadegrays",
    "distance_soft":  "hblur",
    # Camera / Zoom
    "zoom_in":        "zoomin",
    "squeeze_h":      "squeezeh",
    "squeeze_v":      "squeezev",
    # Geometric / Reveal
    "iris_circle":    "circleopen",
    "iris_close":     "circleclose",
    "wipe_diag":      "diagtl",
    "radial_sweep":   "radial",
    "shutter_split":  "horzopen",
    "slide_left":     "slideleft",
}

SFX_KEYWORDS = {
    "whip_left": "whoosh", "whip_right": "whoosh", "whip_up": "whoosh", "whip_down": "whoosh",
    "zoom_in": "riser", "film_burn": "shutter", "shutter_split": "shutter", "wipe_diag": "swoosh",
}


def _probe(p: Path) -> dict:
    r = subprocess.run([
        "ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(p)
    ], capture_output=True, text=True, check=True)
    d = json.loads(r.stdout)
    vs = next(s for s in d["streams"] if s["codec_type"] == "video")
    aus = next((s for s in d["streams"] if s["codec_type"] == "audio"), None)
    num, den = (vs.get("r_frame_rate", "30/1") + "/1").split("/")[:2]
    return {
        "dur": float(d["format"]["duration"]),
        "w": int(vs["width"]),
        "h": int(vs["height"]),
        "fps": round(float(num) / max(1.0, float(den)), 3),
        "has_audio": aus is not None,
    }


def _find_sfx(tx_type: str, sfx_dir: Path | None) -> Path | None:
    if not sfx_dir or not sfx_dir.exists():
        return None
    kw = SFX_KEYWORDS.get(tx_type, "")
    if not kw:
        return None
    for f in sorted(sfx_dir.iterdir()):
        if f.is_file() and f.suffix.lower() in {".wav", ".mp3", ".m4a"} and kw in f.stem.lower():
            return f
    return None


def join_transition(
    clip_a: Path,
    clip_b: Path,
    out: Path,
    tx_type: str = "whip_left",
    tx_dur: float = 0.40,
    sfx_dir: Path | None = None,
    no_sfx: bool = False,
) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    pa, pb = _probe(clip_a), _probe(clip_b)
    tx_dur = max(0.15, min(1.5, min(tx_dur, pa["dur"] * 0.45, pb["dur"] * 0.45)))
    offset = max(0.05, pa["dur"] - tx_dur)
    target_w, target_h = pa["w"], pa["h"]
    target_fps = pa["fps"]
    xf = XFADE_MAP.get(tx_type, "fade")

    inputs = ["-i", str(clip_a), "-i", str(clip_b)]
    fc_parts = [
        f"[0:v]fps={target_fps:.3f},setsar=1,format=yuv420p[va]",
        f"[1:v]scale={target_w}:{target_h}:force_original_aspect_ratio=decrease:flags=lanczos,"
        f"pad={target_w}:{target_h}:(ow-iw)/2:(oh-ih)/2,fps={target_fps:.3f},setsar=1,format=yuv420p[vb]",
        f"[va][vb]xfade=transition={xf}:duration={tx_dur:.3f}:offset={offset:.3f}[vout]",
    ]

    maps = ["-map", "[vout]"]
    audio_args: list[str] = []
    if pa["has_audio"] or pb["has_audio"]:
        a_expr = f"[0:a]aresample=48000,aformat=channel_layouts=stereo[aa]" if pa["has_audio"] else f"anullsrc=r=48000:cl=stereo,atrim=0:{pa['dur']:.3f}[aa]"
        b_expr = f"[1:a]aresample=48000,aformat=channel_layouts=stereo[ab]" if pb["has_audio"] else f"anullsrc=r=48000:cl=stereo,atrim=0:{pb['dur']:.3f}[ab]"
        fc_parts.extend([a_expr, b_expr, f"[aa][ab]acrossfade=d={tx_dur:.3f}:c1=tri:c2=tri[a_base]"])
        sfx_p = None if no_sfx else _find_sfx(tx_type, sfx_dir)
        if sfx_p is not None:
            delay_ms = max(0, int(round((offset - 0.08) * 1000)))
            inputs += ["-i", str(sfx_p)]
            fc_parts.append(f"[2:a]aresample=48000,aformat=channel_layouts=stereo,volume=-22dB,adelay={delay_ms}|{delay_ms}[sfx]")
            fc_parts.append("[a_base][sfx]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[aout]")
        else:
            fc_parts.append("[a_base]anull[aout]")
        maps += ["-map", "[aout]"]
        audio_args = ["-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2"]
    else:
        audio_args = ["-an"]

    subprocess.run([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        *inputs, "-filter_complex", ";".join(fc_parts), *maps,
        "-c:v", "libx264", "-preset", "fast", "-crf", "10", "-bf", "0", "-g", "15",
        "-pix_fmt", "yuv420p", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        *audio_args, "-movflags", "+faststart", str(out),
    ], check=True)
    print(f"TRANSITION_OK ({tx_type}->{xf}, {target_w}x{target_h}@{target_fps:.2f}p, audio={'yes' if (pa['has_audio'] or pb['has_audio']) else 'no'}): {out}")


def join_sequence(clips: list[Path], out: Path, tx_type: str, tx_dur: float, sfx_dir: Path | None, no_sfx: bool) -> None:
    if len(clips) < 2:
        raise ValueError("Sequence requires at least 2 video clips.")
    import tempfile
    with tempfile.TemporaryDirectory(prefix="ovs_txseq_") as td:
        cur = clips[0]
        for i, nxt in enumerate(clips[1:], 1):
            step_out = out if i == len(clips) - 1 else (Path(td) / f"step_{i}.mp4")
            join_transition(cur, nxt, step_out, tx_type, tx_dur, sfx_dir, no_sfx)
            cur = step_out


def main() -> None:
    ap = argparse.ArgumentParser(description="18 4K/60p audio-preserving cinema transitions.")
    ap.add_argument("--a", default="", help="First clip")
    ap.add_argument("--b", default="", help="Second clip")
    ap.add_argument("--sequence", default="", help="Comma-separated list of clips to join in order")
    ap.add_argument("--type", default="whip_left", choices=list(XFADE_MAP.keys()))
    ap.add_argument("--duration", type=float, default=0.40)
    ap.add_argument("--sfx-dir", default=str(ROOT / "assets" / "audio" / "sfx"))
    ap.add_argument("--no-sfx", action="store_true", help="Disable automatic -22 dB transition SFX")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    sdir = Path(args.sfx_dir) if args.sfx_dir else None
    if args.sequence:
        clips = [Path(c.strip()) for c in args.sequence.split(",") if c.strip()]
        join_sequence(clips, Path(args.out), args.type, args.duration, sdir, args.no_sfx)
    else:
        if not (args.a and args.b):
            ap.error("Provide --a and --b, or --sequence a.mp4,b.mp4,c.mp4")
        join_transition(Path(args.a), Path(args.b), Path(args.out), args.type, args.duration, sdir, args.no_sfx)


if __name__ == "__main__":
    main()

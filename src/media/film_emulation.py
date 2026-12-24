#!/usr/bin/env python3
"""
35mm Optical Film Emulation Pass (zero AI tokens, FFmpeg CPU-native).
Applies tunable cinema polish:
  - 3D .cube LUT with adjustable strength (0.0 -> 1.0)
  - Subtle warm optical highlight halation & Pro-Mist bloom
  - Optional 2.39:1 anamorphic or 2.00:1 matte framing
  - Subtle luminance 35mm grain + gentle cinema vignette

Usage:
  python ovs.py film-look --input in.mp4 --out out.mp4 --lut assets/luts/teal_orange_cinema.cube \
      --lut-strength 0.72 --halation 0.22 --bloom 0.14 --grain 4
"""
from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _esc_filter_path(p: Path) -> str:
    return str(p).replace("\\", "/").replace(":", "\\:")


def apply_film_look(
    src: Path,
    out: Path,
    lut_path: Path | None = None,
    lut_strength: float = 0.75,
    halation: float = 0.18,
    bloom: float = 0.12,
    grain: int = 4,
    aspect_matte: str = "none",
    vignette: bool = True,
) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    steps: list[str] = []
    cur = "[0:v]"
    tag = 0

    def next_tag() -> str:
        nonlocal tag
        tag += 1
        return f"[v{tag}]"

    # 1. Tunable 3D LUT blend
    if lut_path and lut_path.exists() and lut_strength > 0:
        lut_s = max(0.0, min(1.0, lut_strength))
        esc = _esc_filter_path(lut_path)
        if lut_s >= 0.99:
            nxt = next_tag()
            steps.append(f"{cur}lut3d='{esc}'{nxt}")
            cur = nxt
        else:
            a, b, nxt = next_tag(), next_tag(), next_tag()
            steps.append(f"{cur}split=2{a}{b}")
            l_out = next_tag()
            steps.append(f"{b}lut3d='{esc}'{l_out}")
            steps.append(f"{a}{l_out}blend=all_expr='A*(1-{lut_s:.3f})+B*{lut_s:.3f}'{nxt}")
            cur = nxt

    # 2. Subtle warm 35mm highlight halation + soft Pro-Mist bloom
    if halation > 0 or bloom > 0:
        hal_s = max(0.0, min(0.45, halation + bloom * 0.6))
        a, b, hi, nxt = next_tag(), next_tag(), next_tag(), next_tag()
        steps.append(f"{cur}split=2{a}{b}")
        # Isolate bright highlights, blur softly, warm slightly, screen-blend gently!
        steps.append(f"{b}lutyuv=y='if(gt(val,185),val-185,0)*2.5':u=120:v=142,gblur=sigma=12{hi}")
        steps.append(f"{a}{hi}blend=all_mode=screen:all_opacity={hal_s:.3f}{nxt}")
        cur = nxt

    # 3. Subtle 35mm luminance grain + optical vignette + optional cinema matte
    tail_filters: list[str] = []
    if grain > 0:
        tail_filters.append(f"noise=alls={int(grain)}:allf=t+u")
    if vignette:
        tail_filters.append("vignette=PI/6")
    if aspect_matte == "2.39:1":
        # Safe theatrical widescreen bars on landscape frames
        tail_filters.append("drawbox=x=0:y=0:w=iw:h=ih*0.12:color=black:t=fill,drawbox=x=0:y=ih*0.88:w=iw:h=ih*0.12:color=black:t=fill")
    elif aspect_matte == "2.00:1":
        tail_filters.append("drawbox=x=0:y=0:w=iw:h=ih*0.055:color=black:t=fill,drawbox=x=0:y=ih*0.945:w=iw:h=ih*0.055:color=black:t=fill")

    if tail_filters:
        steps.append(f"{cur}{','.join(tail_filters)}[vout]")
    else:
        steps.append(f"{cur}null[vout]")

    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", str(src),
        "-filter_complex", ";".join(steps),
        "-map", "[vout]", "-map", "0:a?",
        "-c:v", "libx264", "-profile:v", "high", "-preset", "slow", "-crf", "14",
        "-pix_fmt", "yuv420p", "-c:a", "copy",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
        "-movflags", "+faststart", str(out),
    ]
    subprocess.run(cmd, check=True)
    print(f"FILM_LOOK_OK: {out} ({out.stat().st_size:,} bytes)")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--lut", default=str(ROOT / "assets" / "luts" / "neutral_film_balance.cube"))
    ap.add_argument("--lut-strength", type=float, default=0.75)
    ap.add_argument("--halation", type=float, default=0.0, help="Opt-in warm film halation (0.0 keeps crisp sharp edges)")
    ap.add_argument("--bloom", type=float, default=0.0, help="Opt-in Pro-Mist bloom (0.0 keeps crisp sharp edges)")
    ap.add_argument("--grain", type=int, default=0, help="Opt-in 35mm grain (0 keeps digital sharpness)")
    ap.add_argument("--matte", default="none", choices=["none", "2.00:1", "2.39:1"])
    ap.add_argument("--no-vignette", action="store_true")
    args = ap.parse_args()
    apply_film_look(
        Path(args.input), Path(args.out), Path(args.lut) if args.lut else None,
        args.lut_strength, args.halation, args.bloom, args.grain, args.matte, not args.no_vignette,
    )


if __name__ == "__main__":
    main()

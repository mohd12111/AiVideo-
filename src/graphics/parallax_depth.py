#!/usr/bin/env python3
"""
2.5D Parallax Depth Compositor v2 (zero AI tokens, 4K + multi-aspect + 3 curves).
Creates the Apple Keynote / Netflix documentary text-behind-subject depth effect.

Usage:
  python ovs.py parallax --bg bg.jpg --fg cut.png --title "PRECISION" --res 4k --curve keynote_push --out scene.html
"""
from __future__ import annotations

import argparse
import html
from pathlib import Path

RES_MAP = {
    ("1080p", "9:16"): (1080, 1920), ("1080p", "16:9"): (1920, 1080), ("1080p", "1:1"): (1080, 1080),
    ("4k", "9:16"): (2160, 3840), ("4k", "16:9"): (3840, 2160), ("4k", "1:1"): (2160, 2160),
}
CURVES = {
    "keynote_push":   ("1.08", "1.00", "0.98", "1.07", "24", "0"),
    "counter_drift":  ("1.00", "1.07", "1.05", "0.99", "-18", "14"),
    "cinematic_rise": ("1.06", "1.01", "0.96", "1.04", "42", "-12"),
}


def build_parallax_html(
    bg_src: str,
    fg_src: str,
    title: str,
    out_html: Path,
    subtitle: str = "",
    duration: float = 4.0,
    accent: str = "#f5c96a",
    res: str = "4k",
    aspect: str = "9:16",
    curve: str = "keynote_push",
    blur_px: int = 12,
    comp_id: str = "parallax-depth",
) -> None:
    width, height = RES_MAP.get((res.lower(), aspect), (2160, 3840))
    sc = min(width, height) / 1080.0
    bs0, bs1, fs0, fs1, ty0, ty1 = CURVES.get(curve, CURVES["keynote_push"])
    safe_t = html.escape(title)
    safe_s = html.escape(subtitle)
    doc = f"""<template>
  <style>
    #root {{ position: absolute; inset: 0; overflow: hidden; background: #0c0f14; }}
    .p-bg {{
      position: absolute; inset: -4%; width: 108%; height: 108%; object-fit: cover;
      filter: blur({int(blur_px * sc)}px) brightness(0.55); z-index: 1;
    }}
    .p-vig {{
      position: absolute; inset: 0; z-index: 1; pointer-events: none;
      background: radial-gradient(circle at 50% 45%, transparent 38%, rgba(0,0,0,0.62) 100%);
    }}
    .p-title-wrap {{
      position: absolute; left: {int(64*sc)}px; right: {int(64*sc)}px; top: 30%;
      text-align: center; z-index: 2; pointer-events: none;
    }}
    .p-sub {{
      font-family: "Inter", sans-serif; font-weight: 700; font-size: {int(32*sc)}px;
      letter-spacing: 0.24em; color: {accent}; text-transform: uppercase; margin-bottom: {int(14*sc)}px;
    }}
    .p-title {{
      font-family: "Inter", sans-serif; font-weight: 900; font-size: {int(118*sc)}px;
      line-height: 0.96; letter-spacing: -0.04em; color: #f8fafc;
      text-transform: uppercase; text-shadow: 0 {int(18*sc)}px {int(42*sc)}px rgba(0,0,0,0.68);
    }}
    .p-fg {{
      position: absolute; left: 50%; bottom: 0; max-width: 92%; max-height: 78%;
      transform: translateX(-50%); object-fit: contain; z-index: 3;
      filter: drop-shadow(0 {int(28*sc)}px {int(50*sc)}px rgba(0,0,0,0.72));
    }}
  </style>
  <div id="root" data-composition-id="{comp_id}" data-width="{width}" data-height="{height}">
    <img id="pd-bg" class="p-bg" src="{bg_src}" alt="" />
    <div class="p-vig"></div>
    <div id="pd-txt" class="p-title-wrap">
      {f'<div class="p-sub">{safe_s}</div>' if safe_s else ''}
      <div class="p-title">{safe_t}</div>
    </div>
    <img id="pd-fg" class="p-fg" src="{fg_src}" alt="" />
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
    tl.fromTo("#pd-bg", {{ scale: {bs0} }}, {{ scale: {bs1}, duration: {duration:.2f}, ease: "power1.out" }}, 0);
    tl.fromTo("#pd-txt", {{ opacity: 0, y: {int(float(ty0)*sc)}, scale: 0.96 }}, {{ opacity: 1, y: {int(float(ty1)*sc)}, scale: 1.02, duration: {duration * 0.85:.2f}, ease: "power3.out" }}, 0.12);
    tl.fromTo("#pd-fg", {{ scale: {fs0}, y: {int(18*sc)} }}, {{ scale: {fs1}, y: 0, duration: {duration:.2f}, ease: "power1.out" }}, 0);
    window.__timelines = window.__timelines || {{}};
    window.__timelines["{comp_id}"] = tl;
  </script>
</template>
"""
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(doc, encoding="utf-8")
    print(f"PARALLAX_OK ({width}x{height}, {curve}): {out_html}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bg", required=True)
    ap.add_argument("--fg", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--subtitle", default="")
    ap.add_argument("--duration", type=float, default=4.0)
    ap.add_argument("--accent", default="#f5c96a")
    ap.add_argument("--res", default="4k", choices=["1080p", "4k"])
    ap.add_argument("--aspect", default="9:16", choices=["9:16", "16:9", "1:1"])
    ap.add_argument("--curve", default="keynote_push", choices=list(CURVES.keys()))
    ap.add_argument("--blur", type=int, default=12)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    build_parallax_html(args.bg, args.fg, args.title, Path(args.out), args.subtitle, args.duration, args.accent, args.res, args.aspect, args.curve, args.blur)


if __name__ == "__main__":
    main()

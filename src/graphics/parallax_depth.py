#!/usr/bin/env python3
"""
2.5D Parallax Depth Compositor (zero AI tokens, HyperFrames HTML + Pillow/rembg).
Creates the signature Apple Keynote / Netflix documentary depth effect:
  - Softly blurred darkened background plate (slow zoom OUT)
  - Crisp editorial headline floating BETWEEN background & foreground
  - Transparent subject/product cutout in front (slow zoom IN)

Usage:
  python ovs.py parallax --bg bg.jpg --fg cutout.png --title "PRECISION" \
      --out parallax_scene.html --duration 4.0 --accent "#f5c96a"
"""
from __future__ import annotations

import argparse
import html
from pathlib import Path


def build_parallax_html(
    bg_src: str,
    fg_src: str,
    title: str,
    out_html: Path,
    subtitle: str = "",
    duration: float = 4.0,
    accent: str = "#f5c96a",
    width: int = 1080,
    height: int = 1920,
    comp_id: str = "parallax-depth",
) -> None:
    safe_t = html.escape(title)
    safe_s = html.escape(subtitle)
    doc = f"""<template>
  <style>
    #root {{ position: absolute; inset: 0; overflow: hidden; background: #0c0f14; }}
    .p-bg {{
      position: absolute; inset: -4%; width: 108%; height: 108%; object-fit: cover;
      filter: blur(10px) brightness(0.55); z-index: 1;
    }}
    .p-title-wrap {{
      position: absolute; left: 64px; right: 64px; top: 32%;
      text-align: center; z-index: 2; pointer-events: none;
    }}
    .p-sub {{
      font-family: "Inter", sans-serif; font-weight: 700; font-size: 32px;
      letter-spacing: 0.24em; color: {accent}; text-transform: uppercase; margin-bottom: 14px;
    }}
    .p-title {{
      font-family: "Inter", sans-serif; font-weight: 900; font-size: 118px;
      line-height: 0.96; letter-spacing: -0.04em; color: #f8fafc;
      text-transform: uppercase; text-shadow: 0 18px 42px rgba(0,0,0,0.65);
    }}
    .p-fg {{
      position: absolute; left: 50%; bottom: 0; max-width: 92%; max-height: 78%;
      transform: translateX(-50%); object-fit: contain; z-index: 3;
      filter: drop-shadow(0 28px 50px rgba(0,0,0,0.7));
    }}
  </style>
  <div id="root" data-composition-id="{comp_id}" data-width="{width}" data-height="{height}">
    <img id="pd-bg" class="p-bg" src="{bg_src}" alt="" />
    <div id="pd-txt" class="p-title-wrap">
      {f'<div class="p-sub">{safe_s}</div>' if safe_s else ''}
      <div class="p-title">{safe_t}</div>
    </div>
    <img id="pd-fg" class="p-fg" src="{fg_src}" alt="" />
  </div>
  <script>
    const tl = gsap.timeline({{ paused: true }});
    tl.fromTo("#pd-bg", {{ scale: 1.08 }}, {{ scale: 1.00, duration: {duration:.2f}, ease: "power1.out" }}, 0);
    tl.fromTo("#pd-txt", {{ opacity: 0, y: 24, scale: 0.96 }}, {{ opacity: 1, y: 0, scale: 1.02, duration: {duration * 0.85:.2f}, ease: "power3.out" }}, 0.12);
    tl.fromTo("#pd-fg", {{ scale: 0.98, y: 18 }}, {{ scale: 1.07, y: 0, duration: {duration:.2f}, ease: "power1.out" }}, 0);
    window.__timelines = window.__timelines || {{}};
    window.__timelines["{comp_id}"] = tl;
  </script>
</template>
"""
    out_html.parent.mkdir(parents=True, exist_ok=True)
    out_html.write_text(doc, encoding="utf-8")
    print(f"PARALLAX_OK: {out_html}")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--bg", required=True)
    ap.add_argument("--fg", required=True)
    ap.add_argument("--title", required=True)
    ap.add_argument("--subtitle", default="")
    ap.add_argument("--duration", type=float, default=4.0)
    ap.add_argument("--accent", default="#f5c96a")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    build_parallax_html(args.bg, args.fg, args.title, Path(args.out), args.subtitle, args.duration, args.accent)


if __name__ == "__main__":
    main()

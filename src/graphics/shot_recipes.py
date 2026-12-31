#!/usr/bin/env python3
"""Open Video Studio — Shot Recipe Catalog & Domain Theme Frames.

Zero-Node HTML/CSS/SVG/GSAP catalog adapted from Apache-2.0 taxonomy concepts
(Vincentwei1021/video-shotcraft). Universal & product-agnostic.

CLI:
  python ovs.py shots list [--category opening] [--json]
  python ovs.py shots show <recipe_id>
  python ovs.py shots frames
  python ovs.py shots render-html <recipe_id> --title "Headline" --out preview.html
"""
from __future__ import annotations

import argparse
import html as _html
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
CATALOG_PATH = ROOT / "assets" / "templates" / "shot_recipes.json"


def load_catalog() -> dict[str, Any]:
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def list_recipes(category: str | None = None, role: str | None = None) -> list[dict[str, Any]]:
    recipes = list(load_catalog().get("recipes") or [])
    if category:
        c = category.strip().lower()
        recipes = [r for r in recipes if str(r.get("category", "")).lower() == c]
    if role:
        rl = role.strip().lower()
        recipes = [r for r in recipes if rl in [str(x).lower() for x in (r.get("roles") or [])]]
    return recipes


def list_theme_frames() -> list[dict[str, Any]]:
    return list(load_catalog().get("theme_frames") or [])


def get_recipe(recipe_id: str) -> dict[str, Any]:
    for r in load_catalog().get("recipes") or []:
        if r.get("id") == recipe_id:
            return r
    raise KeyError(f"Unknown shot recipe '{recipe_id}'")


def get_theme_frame(frame_id: str) -> dict[str, Any]:
    for f in load_catalog().get("theme_frames") or []:
        if f.get("id") == frame_id:
            return f
    raise KeyError(f"Unknown theme frame '{frame_id}'")


def pick_recipe_for_role(role: str) -> dict[str, Any]:
    matches = list_recipes(role=role)
    return matches[0] if matches else get_recipe("two_tone_editorial_line")


def theme_frame_css() -> str:
    return """
.ovs-frame-clean { position: relative; overflow: hidden; border-radius: 0; }
.ovs-frame-browser { position: relative; overflow: hidden; border-radius: 18px; border: 2px solid rgba(15,23,42,0.16); background: #fff; box-shadow: 0 24px 60px rgba(15,23,42,0.18); padding-top: 40px; }
.ovs-frame-browser::before { content: "• • •"; position: absolute; top: 9px; left: 16px; color: #94a3b8; font-size: 16px; letter-spacing: 3px; }
.ovs-frame-blueprint { position: relative; overflow: hidden; border-radius: 20px; border: 2px solid #c8922c; background: #fbf7ed; background-image: linear-gradient(rgba(200,146,44,0.12) 1px, transparent 1px), linear-gradient(90deg, rgba(200,146,44,0.12) 1px, transparent 1px); background-size: 32px 32px; padding: 20px; }
.ovs-frame-filmstrip { position: relative; overflow: hidden; border-radius: 10px; background: #0f172a; padding: 24px 16px; border: 2px solid #334155; }
.ovs-frame-instant { position: relative; overflow: hidden; border-radius: 6px; background: #fffdf8; padding: 18px 18px 54px; box-shadow: 0 22px 50px rgba(15,23,42,0.20); }
.ovs-frame-editorial { position: relative; overflow: hidden; border-radius: 16px; border: 1.5px solid rgba(15,23,42,0.22); background: rgba(255,253,247,0.96); padding: 24px; }
.ovs-frame-mobile { position: relative; overflow: hidden; border-radius: 42px; border: 10px solid #111827; background: #000; box-shadow: 0 28px 64px rgba(15,23,42,0.28); }
.ovs-frame-corners { position: relative; overflow: hidden; border-radius: 0; }
.ovs-frame-corners::before, .ovs-frame-corners::after { content: ""; position: absolute; width: 36px; height: 36px; border: 2.5px solid rgba(200,146,44,0.75); pointer-events: none; z-index: 5; }
.ovs-frame-corners::before { top: 20px; left: 20px; border-right: 0; border-bottom: 0; }
.ovs-frame-corners::after { bottom: 20px; right: 20px; border-left: 0; border-top: 0; }
""".strip()


def wrap_in_theme_frame(inner_html: str, frame_id: str = "clean_borderless") -> str:
    frame = get_theme_frame(frame_id)
    cls = _html.escape(str(frame["css_class"]), quote=True)
    return f'<div class="{cls}" data-ovs-frame="{_html.escape(frame_id, quote=True)}">{inner_html}</div>'


def render_schematic_svg(steps: list[str], accent: str = "#c8922c", ink: str = "#1e1b4b") -> str:
    """Clean-room vector line-art schematic companion (boxes + connecting arrows)."""
    clean_steps = [s.strip() for s in steps if s and s.strip()][:4]
    if not clean_steps:
        return ""
    box_w, gap, h = 190, 44, 72
    total_w = len(clean_steps) * box_w + (len(clean_steps) - 1) * gap + 24
    parts = [f'<svg viewBox="0 0 {total_w} 96" width="100%" role="img" aria-label="Flow schematic">']
    for i, label in enumerate(clean_steps):
        x = 12 + i * (box_w + gap)
        parts.append(
            f'<rect x="{x}" y="12" width="{box_w}" height="{h}" rx="14" fill="#fffdf7" stroke="{accent}" stroke-width="2.5"/>'
            f'<text x="{x + box_w / 2:.1f}" y="53" text-anchor="middle" fill="{ink}" font-family="system-ui,sans-serif" font-size="16" font-weight="700">{_html.escape(label[:22])}</text>'
        )
        if i < len(clean_steps) - 1:
            ax1 = x + box_w + 6
            ax2 = x + box_w + gap - 8
            parts.append(
                f'<line x1="{ax1}" y1="48" x2="{ax2}" y2="48" stroke="{accent}" stroke-width="3" stroke-linecap="round"/>'
                f'<polyline points="{ax2 - 7},41 {ax2},48 {ax2 - 7},55" fill="none" stroke="{accent}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>'
            )
    parts.append("</svg>")
    return "".join(parts)


def render_recipe_html(
    recipe_id: str,
    title: str = "Your Headline Here",
    subtitle: str = "Concise supporting line",
    accent: str = "#c8922c",
    frame_id: str = "editorial_card",
    width: int = 1080,
    height: int = 1920,
) -> str:
    recipe = get_recipe(recipe_id)
    inner = (
        f'<div style="padding:48px 36px;text-align:center;">'
        f'<div style="display:inline-block;padding:8px 22px;border-radius:999px;background:{_html.escape(accent)};color:#fff;font-weight:800;font-size:18px;letter-spacing:0.12em;text-transform:uppercase;margin-bottom:24px;">{_html.escape(recipe["category"])}</div>'
        f'<h1 style="font-size:74px;line-height:1.02;color:#1e1b4b;margin:0 0 18px;font-weight:900;">{_html.escape(title)}</h1>'
        f'<p style="font-size:32px;line-height:1.35;color:#475569;margin:0 0 28px;">{_html.escape(subtitle)}</p>'
        f'{render_schematic_svg(["Hook", "Proof", "Action"], accent=accent)}'
        f'</div>'
    )
    framed = wrap_in_theme_frame(inner, frame_id=frame_id)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="ovs-recipe" content="{_html.escape(recipe_id, quote=True)}" />
<style>
  * {{ box-sizing: border-box; }}
  html, body {{ margin: 0; width: {width}px; height: {height}px; overflow: hidden; background: #f8f5ee; font-family: system-ui, -apple-system, sans-serif; display: flex; align-items: center; justify-content: center; padding: 64px; }}
  {theme_frame_css()}
</style>
</head>
<body>
  <div style="width:100%;">{framed}</div>
</body>
</html>
"""


def main() -> None:
    ap = argparse.ArgumentParser(description="Open Video Studio — Shot Recipes & Theme Frames")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_list = sub.add_parser("list", help="List shot recipes")
    p_list.add_argument("--category", default="")
    p_list.add_argument("--role", default="")
    p_list.add_argument("--json", action="store_true")

    p_show = sub.add_parser("show", help="Show one shot recipe")
    p_show.add_argument("recipe_id")

    p_frames = sub.add_parser("frames", help="List 8 domain theme frames")
    p_frames.add_argument("--json", action="store_true")

    p_ren = sub.add_parser("render-html", help="Render standalone HTML snippet preview")
    p_ren.add_argument("recipe_id")
    p_ren.add_argument("--title", default="Your Headline Here")
    p_ren.add_argument("--subtitle", default="Concise supporting line")
    p_ren.add_argument("--accent", default="#c8922c")
    p_ren.add_argument("--frame", default="editorial_card")
    p_ren.add_argument("--out", required=True, type=Path)

    args = ap.parse_args()
    if args.cmd == "list":
        rows = list_recipes(category=args.category or None, role=args.role or None)
        if args.json:
            print(json.dumps(rows, indent=2))
        else:
            for r in rows:
                print(f"{r['id']:<28} [{r['category']:<11}] {r['duration_sec']:>4.1f}s  {r['motion']}")
    elif args.cmd == "show":
        print(json.dumps(get_recipe(args.recipe_id), indent=2))
    elif args.cmd == "frames":
        frames = list_theme_frames()
        if args.json:
            print(json.dumps(frames, indent=2))
        else:
            for f in frames:
                print(f"{f['id']:<24} {f['label']:<26} {f['description']}")
    elif args.cmd == "render-html":
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(
            render_recipe_html(args.recipe_id, title=args.title, subtitle=args.subtitle, accent=args.accent, frame_id=args.frame),
            encoding="utf-8",
        )
        print(f"SHOT_HTML_OK: {args.out}")


if __name__ == "__main__":
    main()

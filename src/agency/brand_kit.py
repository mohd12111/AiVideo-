#!/usr/bin/env python3
"""
Multi-Client Brand Kit Manager (zero AI tokens; stored strictly in gitignored clients/).
Usage:
  python ovs.py client init acme_cafe --name "Acme Cafe" --preset food_beverage --accent "#d9a441" --cta "ORDER NOW"
  python ovs.py client list
  python ovs.py client show acme_cafe
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLIENTS_DIR = ROOT / "clients"


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9_\-]", "_", text.strip().lower()).strip("_") or "client_01"


def init_client(slug: str, name: str, preset: str, accent: str, cta: str, lut: str, loudness: str, watermark: str) -> Path:
    s = slugify(slug)
    cdir = CLIENTS_DIR / s
    cdir.mkdir(parents=True, exist_ok=True)
    (cdir / "assets").mkdir(exist_ok=True)
    kit = {
        "slug": s,
        "business_name": name or slug,
        "default_preset": preset,
        "brand_color": accent,
        "secondary_color": "#0c0f14",
        "font_display": "Inter",
        "default_lut": lut,
        "halation": 0.16,
        "loudness_target": loudness,
        "default_cta": cta,
        "default_watermark": watermark or f"DRAFT — {name.upper() if name else s.upper()} — APPROVAL COPY",
        "logo_light": "",
        "logo_dark": "",
        "notes": "Add light/dark logos into clients/<slug>/assets/ and reference them here.",
    }
    p = cdir / "brand.json"
    p.write_text(json.dumps(kit, indent=2) + "\n", encoding="utf-8")
    print(f"CLIENT_INIT_OK: {p}")
    return p


def load_client(slug: str) -> dict:
    p = CLIENTS_DIR / slugify(slug) / "brand.json"
    if not p.exists():
        raise FileNotFoundError(f"Client brand kit not found: {p}")
    return json.loads(p.read_text(encoding="utf-8"))


def list_clients() -> list[dict]:
    if not CLIENTS_DIR.exists():
        return []
    out = []
    for d in sorted(x for x in CLIENTS_DIR.iterdir() if x.is_dir()):
        bp = d / "brand.json"
        if bp.exists():
            out.append(json.loads(bp.read_text(encoding="utf-8")))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_init = sub.add_parser("init")
    p_init.add_argument("slug")
    p_init.add_argument("--name", default="")
    p_init.add_argument("--preset", default="general_clean")
    p_init.add_argument("--accent", default="#d9a441")
    p_init.add_argument("--cta", default="CONTACT US")
    p_init.add_argument("--lut", default="assets/luts/warm_commercial.cube")
    p_init.add_argument("--loudness", default="social", choices=["social", "youtube", "podcast", "cinema"])
    p_init.add_argument("--watermark", default="")

    sub.add_parser("list")
    p_show = sub.add_parser("show")
    p_show.add_argument("slug")

    args = ap.parse_args()
    if args.cmd == "init":
        init_client(args.slug, args.name, args.preset, args.accent, args.cta, args.lut, args.loudness, args.watermark)
    elif args.cmd == "list":
        print(json.dumps(list_clients(), indent=2))
    elif args.cmd == "show":
        print(json.dumps(load_client(args.slug), indent=2))


if __name__ == "__main__":
    main()

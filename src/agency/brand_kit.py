#!/usr/bin/env python3
"""
Multi-Client Brand Kit & Auto-Folder Manager (zero AI tokens; stored strictly in gitignored clients/).

Every client gets a clean self-contained folder separating MANUAL uploads from AUTO-CREATED outputs:
  clients/<slug>/
    brand.json
    README.txt
    assets/logos/                  <- Client light/dark logos
    01_raw_uploads/                <- YOU drop raw clips, photos & brief here
    02_auto_workspace/             <- AUTO-CREATED by tools (safe to ignore)
      merged_rough_cuts/
      analysis_and_scripts/
      project_scenes/
      previews/
    03_final_deliveries/           <- Final approved masters, covers & Delivery ZIP

Usage:
  python ovs.py client init acme_cafe --name "Acme Cafe" --preset food_beverage --accent "#d9a441" --cta "ORDER NOW"
  python ovs.py client new-project acme_cafe launch_reel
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

AUTO_SUBDIRS = [
    "assets/logos",
    "01_raw_uploads",
    "02_auto_workspace/merged_rough_cuts",
    "02_auto_workspace/analysis_and_scripts",
    "02_auto_workspace/project_scenes",
    "02_auto_workspace/previews",
    "03_final_deliveries",
]


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9_\-]", "_", text.strip().lower()).strip("_") or "client_01"


def ensure_client_tree(cdir: Path, display_name: str) -> None:
    for rel in AUTO_SUBDIRS:
        (cdir / rel).mkdir(parents=True, exist_ok=True)
    readme = cdir / "README.txt"
    if not readme.exists():
        readme.write_text(
            f"Client Folder: {display_name}\n"
            "====================================\n"
            "1. Drop raw videos, photos & briefs into: 01_raw_uploads/<project_name>/\n"
            "2. Drop light/dark logos into:            assets/logos/\n"
            "3. Auto-created work files live inside:   02_auto_workspace/ (managed by tools)\n"
            "4. Final approved masters & ZIP land in:  03_final_deliveries/\n",
            encoding="utf-8",
        )


def init_client(slug: str, name: str, preset: str, accent: str, cta: str, lut: str, loudness: str, watermark: str) -> Path:
    s = slugify(slug)
    cdir = CLIENTS_DIR / s
    display = name or slug
    ensure_client_tree(cdir, display)
    kit = {
        "slug": s,
        "business_name": display,
        "default_preset": preset,
        "brand_color": accent,
        "secondary_color": "#0c0f14",
        "font_display": "Inter",
        "default_lut": lut,
        "halation": 0.16,
        "loudness_target": loudness,
        "default_cta": cta,
        "default_watermark": watermark or f"DRAFT — {display.upper()} — APPROVAL COPY",
        "logo_light": "",
        "logo_dark": "",
        "business_profile": {
            "what_you_sell": "",
            "audience": "",
            "location": "",
            "languages": "",
            "website": "",
            "verified_facts": "",
            "tone": [],
            "music_vibe": "",
            "dos_and_donts": "",
        },
        "folders": {
            "uploads": str(cdir / "01_raw_uploads"),
            "auto_workspace": str(cdir / "02_auto_workspace"),
            "deliveries": str(cdir / "03_final_deliveries"),
            "logos": str(cdir / "assets" / "logos"),
        },
        "notes": "Add light/dark logos into assets/logos/ and raw clips into 01_raw_uploads/<project>/.",
    }
    p = cdir / "brand.json"
    p.write_text(json.dumps(kit, indent=2) + "\n", encoding="utf-8")
    print(f"CLIENT_INIT_OK: {cdir} (all upload & auto folders created)")
    return p


def new_project(slug: str, project: str) -> Path:
    s = slugify(slug)
    pr = slugify(project)
    cdir = CLIENTS_DIR / s
    if not (cdir / "brand.json").exists():
        init_client(s, slug, "general_clean", "#d9a441", "CONTACT US", "assets/luts/warm_commercial.cube", "social", "")
    ensure_client_tree(cdir, s)

    up_dir = cdir / "01_raw_uploads" / pr
    up_dir.mkdir(parents=True, exist_ok=True)
    for sub in ("analysis_and_scripts", "project_scenes", "previews"):
        (cdir / "02_auto_workspace" / sub / pr).mkdir(parents=True, exist_ok=True)
    (cdir / "03_final_deliveries" / pr).mkdir(parents=True, exist_ok=True)

    # Drop starter brief template if missing
    tpl_src = ROOT / "workspace_template" / "01_raw_uploads" / "ad_brief.template.json"
    brief_dst = up_dir / "ad_brief.json"
    if not brief_dst.exists():
        if tpl_src.exists():
            brief_dst.write_text(tpl_src.read_text(encoding="utf-8"), encoding="utf-8")
        else:
            brief_dst.write_text(json.dumps({"business_name": s, "project": pr, "cta": "CONTACT US"}, indent=2) + "\n", encoding="utf-8")

    print(f"PROJECT_CREATED_OK: drop raw clips/photos into {up_dir}")
    return up_dir


def load_client(slug: str) -> dict:
    p = CLIENTS_DIR / slugify(slug) / "brand.json"
    if not p.exists():
        raise FileNotFoundError(f"Client brand kit not found: {p}")
    return json.loads(p.read_text(encoding="utf-8"))


def save_client_profile(slug: str, data: dict) -> dict:
    s = slugify(slug)
    cdir = CLIENTS_DIR / s
    p = cdir / "brand.json"
    if not p.exists():
        init_client(
            s,
            str(data.get("business_name") or data.get("name") or s),
            str(data.get("default_preset") or data.get("preset") or "general_clean"),
            str(data.get("brand_color") or data.get("accent") or "#2563eb"),
            str(data.get("default_cta") or data.get("cta") or "CONTACT US"),
            str(data.get("default_lut") or "neutral_film_balance.cube"),
            str(data.get("loudness_target") or "social"),
            str(data.get("default_watermark") or ""),
        )
    kit = json.loads(p.read_text(encoding="utf-8"))
    for k_dst, k_alts in (
        ("business_name", ("business_name", "name")),
        ("default_preset", ("default_preset", "preset")),
        ("brand_color", ("brand_color", "accent", "accent_color")),
        ("secondary_color", ("secondary_color",)),
        ("default_cta", ("default_cta", "cta")),
        ("default_watermark", ("default_watermark", "watermark")),
    ):
        for alt in k_alts:
            if alt in data and data[alt] not in (None, ""):
                kit[k_dst] = str(data[alt]).strip()
                break
    bp = kit.setdefault("business_profile", {})
    incoming_bp = data.get("business_profile") if isinstance(data.get("business_profile"), dict) else data
    for fk in ("what_you_sell", "audience", "location", "languages", "website", "verified_facts", "music_vibe", "dos_and_donts"):
        if fk in incoming_bp and incoming_bp[fk] is not None:
            bp[fk] = str(incoming_bp[fk]).strip()
    if "tone" in incoming_bp:
        raw_t = incoming_bp["tone"]
        if isinstance(raw_t, list):
            bp["tone"] = [str(x).strip() for x in raw_t if str(x).strip()]
        elif isinstance(raw_t, str):
            bp["tone"] = [x.strip() for x in raw_t.split(",") if x.strip()]
    p.write_text(json.dumps(kit, indent=2) + "\n", encoding="utf-8")
    return kit


def format_business_summary(kit: dict) -> str:
    if not kit:
        return ""
    bp = kit.get("business_profile") or {}
    parts = []
    name = kit.get("business_name") or kit.get("name") or ""
    if name:
        parts.append(f"Client: {name}")
    preset = kit.get("default_preset") or kit.get("preset") or ""
    if preset:
        parts.append(f"Industry: {preset.replace('_', ' ')}")
    if bp.get("what_you_sell"):
        parts.append(f"Offers: {bp['what_you_sell']}")
    if bp.get("audience"):
        parts.append(f"Audience: {bp['audience']}")
    if bp.get("languages"):
        parts.append(f"Languages: {bp['languages']}")
    if bp.get("tone"):
        parts.append(f"Tone: {', '.join(bp['tone'])}")
    if bp.get("music_vibe"):
        parts.append(f"Music: {bp['music_vibe']}")
    if bp.get("dos_and_donts"):
        parts.append(f"Rules: {bp['dos_and_donts']}")
    if bp.get("verified_facts"):
        parts.append(f"Facts: {bp['verified_facts']}")
    return " · ".join(parts)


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

    p_np = sub.add_parser("new-project")
    p_np.add_argument("slug")
    p_np.add_argument("project")

    sub.add_parser("list")
    p_show = sub.add_parser("show")
    p_show.add_argument("slug")

    args = ap.parse_args()
    if args.cmd == "init":
        init_client(args.slug, args.name, args.preset, args.accent, args.cta, args.lut, args.loudness, args.watermark)
    elif args.cmd == "new-project":
        new_project(args.slug, args.project)
    elif args.cmd == "list":
        print(json.dumps(list_clients(), indent=2))
    elif args.cmd == "show":
        print(json.dumps(load_client(args.slug), indent=2))


if __name__ == "__main__":
    main()

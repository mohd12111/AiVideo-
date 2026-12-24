#!/usr/bin/env python3
"""
Timecoded Client Revision Tracker (zero AI tokens).
Converts plain client feedback lines ("00:12 tighten pause", "00:24 swap offer")
into a structured checklist JSON & Markdown across v1 -> v2 -> FINAL.

Usage:
  python ovs.py revisions add project_01 "00:12 tighten intro cut"
  python ovs.py revisions list project_01
  python ovs.py revisions done project_01 1
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from pathlib import Path

import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src" / "core"))
from paths import resolve_project  # noqa: E402


def _path(project: str, client: str | None = None) -> Path:
    return resolve_project(project, client=client, must_exist=False).analysis_dir / "revisions.json"


def _load(project: str, client: str | None = None) -> list[dict]:
    p = _path(project, client)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def _save(project: str, items: list[dict], client: str | None = None) -> None:
    p = _path(project, client)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(items, indent=2) + "\n", encoding="utf-8")
    md = [f"# Revisions — {project}", ""]
    for it in items:
        mark = "x" if it["done"] else " "
        md.append(f"- [{mark}] **#{it['id']}** `{it['created']}` — {it['note']}")
    (p.parent / "REVISIONS.md").write_text("\n".join(md) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    pa = sub.add_parser("add")
    pa.add_argument("project")
    pa.add_argument("note")
    pa.add_argument("--client", default="")
    pl = sub.add_parser("list")
    pl.add_argument("project")
    pl.add_argument("--client", default="")
    pd = sub.add_parser("done")
    pd.add_argument("project")
    pd.add_argument("id", type=int)
    pd.add_argument("--client", default="")

    args = ap.parse_args()
    cli = args.client or None
    items = _load(args.project, cli)
    if args.cmd == "add":
        nid = (max((x["id"] for x in items), default=0) + 1)
        items.append({"id": nid, "note": args.note, "done": False, "created": datetime.now().strftime("%Y-%m-%d %H:%M")})
        _save(args.project, items, cli)
        print(f"REVISION_ADDED: #{nid} -> {_path(args.project, cli)}")
    elif args.cmd == "list":
        print(json.dumps(items, indent=2))
    elif args.cmd == "done":
        for x in items:
            if x["id"] == args.id:
                x["done"] = True
        _save(args.project, items, cli)
        print(f"REVISION_DONE: #{args.id}")


if __name__ == "__main__":
    main()

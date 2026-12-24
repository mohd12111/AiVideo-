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

ROOT = Path(__file__).resolve().parents[2]


def _path(project: str) -> Path:
    return ROOT / "03_analysis_and_scripts" / project / "revisions.json"


def _load(project: str) -> list[dict]:
    p = _path(project)
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def _save(project: str, items: list[dict]) -> None:
    p = _path(project)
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
    pl = sub.add_parser("list")
    pl.add_argument("project")
    pd = sub.add_parser("done")
    pd.add_argument("project")
    pd.add_argument("id", type=int)

    args = ap.parse_args()
    items = _load(args.project)
    if args.cmd == "add":
        nid = (max((x["id"] for x in items), default=0) + 1)
        items.append({"id": nid, "note": args.note, "done": False, "created": datetime.now().strftime("%Y-%m-%d %H:%M")})
        _save(args.project, items)
        print(f"REVISION_ADDED: #{nid}")
    elif args.cmd == "list":
        print(json.dumps(items, indent=2))
    elif args.cmd == "done":
        for x in items:
            if x["id"] == args.id:
                x["done"] = True
        _save(args.project, items)
        print(f"REVISION_DONE: #{args.id}")


if __name__ == "__main__":
    main()
